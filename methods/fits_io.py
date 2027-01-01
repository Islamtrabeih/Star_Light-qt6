"""Pure-NumPy scientific FITS reader, sRGB photometric linearization, asinh display stretch,
and circular aperture + annular sky background + 2D Gaussian PSF photometry (zero Astropy/SciPy).
"""

from __future__ import annotations

import math
import numpy as np
from PyQt6 import QtGui


def srgb_to_linear(arr_0_255: np.ndarray) -> np.ndarray:
    """Decode IEC 61966-2-1 gamma-encoded sRGB [0..255] into physically linear flux [0..1]."""
    c = np.clip(np.asarray(arr_0_255, dtype=np.float64) / 255.0, 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def read_fits(filepath: str) -> tuple[np.ndarray, dict]:
    """Minimal pure-NumPy reader for standard FITS (.fits / .fit) primary HDU images.

    Supports BITPIX = 8, 16, 32, -32, -64 (2D grayscale or 3D RGB cubes), BSCALE, and BZERO.
    Returns (float64_linear_array, header_dict).
    """
    with open(filepath, "rb") as f:
        header: dict[str, object] = {}
        while True:
            block = f.read(2880)
            if not block:
                raise ValueError("Unexpected EOF while reading FITS header.")
            end_found = False
            for offset in range(0, len(block), 80):
                card = block[offset : offset + 80].decode("ascii", errors="ignore")
                key = card[:8].strip()
                if key == "END":
                    end_found = True
                    break
                if "=" in card[8:10]:
                    raw_val = card[10:].split("/")[0].strip()
                    if raw_val.startswith("'") and raw_val.endswith("'"):
                        val: object = raw_val[1:-1].strip()
                    elif raw_val in ("T", "F"):
                        val = raw_val == "T"
                    else:
                        try:
                            val = int(raw_val)
                        except ValueError:
                            try:
                                val = float(raw_val)
                            except ValueError:
                                val = raw_val
                    header[key] = val
            if end_found:
                break

        bitpix = int(header.get("BITPIX", 16))
        naxis = int(header.get("NAXIS", 0))
        if naxis < 2:
            raise ValueError(f"FITS primary HDU has NAXIS={naxis}; expected a 2D or 3D image.")

        dtype_map = {
            8: ">u1",
            16: ">i2",
            32: ">i4",
            -32: ">f4",
            -64: ">f8",
        }
        if bitpix not in dtype_map:
            raise ValueError(f"Unsupported FITS BITPIX={bitpix}.")

        naxis1 = int(header["NAXIS1"])
        naxis2 = int(header["NAXIS2"])
        naxis3 = int(header.get("NAXIS3", 1)) if naxis >= 3 else 1
        count = naxis1 * naxis2 * naxis3
        raw = np.fromfile(f, dtype=dtype_map[bitpix], count=count)
        if raw.size < count:
            raise ValueError("Truncated FITS image data block.")

        bscale = float(header.get("BSCALE", 1.0))
        bzero = float(header.get("BZERO", 0.0))
        data = raw.astype(np.float64) * bscale + bzero
        data = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)

        if naxis >= 3 and naxis3 >= 3:
            cube = data.reshape((naxis3, naxis2, naxis1))
            # Convert (C, H, W) -> (H, W, 3) and flip vertically to match screen coordinates
            img = np.transpose(cube[:3], (1, 2, 0))[::-1, :, :].copy()
        else:
            img = data[: naxis1 * naxis2].reshape((naxis2, naxis1))[::-1, :].copy()

    return img, header


def asinh_stretch_qimage(linear_arr: np.ndarray) -> QtGui.QImage:
    """Apply robust ZScale-like percentile + arcsinh stretch to render linear FITS data as QImage."""
    arr = np.asarray(linear_arr, dtype=np.float64)
    if arr.ndim == 3 and arr.shape[2] >= 3:
        out = np.empty((arr.shape[0], arr.shape[1], 3), dtype=np.uint8)
        for ch in range(3):
            sl = arr[:, :, ch]
            lo, hi = np.percentile(sl, [1.0, 99.6])
            span = max(hi - lo, 1e-12)
            norm = np.clip((sl - lo) / span, 0.0, 1.0)
            stretched = np.arcsinh(10.0 * norm) / math.asinh(10.0)
            out[:, :, ch] = np.clip(stretched * 255.0, 0, 255).astype(np.uint8)
        h, w, _ = out.shape
        qimg = QtGui.QImage(out.data, w, h, 3 * w, QtGui.QImage.Format.Format_RGB888)
        return qimg.copy()

    lo, hi = np.percentile(arr, [1.0, 99.6])
    span = max(hi - lo, 1e-12)
    norm = np.clip((arr - lo) / span, 0.0, 1.0)
    stretched = np.arcsinh(10.0 * norm) / math.asinh(10.0)
    u8 = np.ascontiguousarray(np.clip(stretched * 255.0, 0, 255).astype(np.uint8))
    h, w = u8.shape
    qimg = QtGui.QImage(u8.data, w, h, w, QtGui.QImage.Format.Format_Grayscale8)
    return qimg.copy()


def _sigma_clipped_stats(values: np.ndarray, sigma: float = 3.0, iters: int = 3) -> tuple[float, float]:
    """Iterative sigma-clipped median & robust MAD-based standard deviation for sky background."""
    v = np.asarray(values, dtype=np.float64).ravel()
    if v.size == 0:
        return 0.0, 0.0
    for _ in range(iters):
        med = float(np.median(v))
        mad = float(np.median(np.abs(v - med)))
        std = 1.4826 * mad if mad > 1e-12 else float(np.std(v))
        if std <= 1e-12:
            return med, std
        mask = np.abs(v - med) <= sigma * std
        if not np.any(mask) or int(np.sum(mask)) == v.size:
            break
        v = v[mask]
    med = float(np.median(v))
    mad = float(np.median(np.abs(v - med)))
    std = 1.4826 * mad if mad > 1e-12 else float(np.std(v))
    return med, std


def circular_aperture_psf_photometry(patch_2d: np.ndarray) -> dict:
    """Perform sub-pixel 2D Gaussian PSF centroiding & circular aperture + annular sky photometry.

    Parameters
    ----------
    patch_2d : np.ndarray
        Linear-flux 2D image crop around a target star or transient source.
    """
    arr = np.asarray(patch_2d, dtype=np.float64)
    h, w = arr.shape
    yy, xx = np.indices((h, w), dtype=np.float64)

    # Locate brightest source peak (avoiding 1-pixel border artifacts if large enough)
    if h > 6 and w > 6:
        inner = arr[2:-2, 2:-2]
        py_i, px_i = np.unravel_index(int(np.argmax(inner)), inner.shape)
        py, px = float(py_i + 2), float(px_i + 2)
    else:
        py_i, px_i = np.unravel_index(int(np.argmax(arr)), arr.shape)
        py, px = float(py_i), float(px_i)

    # Adaptive aperture & sky annulus radii based on ROI size
    r_max = 0.48 * min(h, w)
    r_ap = max(2.5, min(12.0, 0.25 * min(h, w)))
    r_in = max(r_ap + 1.5, 0.32 * min(h, w))
    r_out = max(r_in + 2.0, r_max)

    dist = np.hypot(xx - px, yy - py)
    annulus_mask = (dist >= r_in) & (dist <= r_out)
    sky_vals = arr[annulus_mask] if np.count_nonzero(annulus_mask) >= 8 else arr.ravel()
    sky_med, sky_std = _sigma_clipped_stats(sky_vals)

    sub = arr - sky_med

    # Sub-pixel 2D Gaussian-weighted iterative centroid & second-moment FWHM
    xc, yc = px, py
    for _ in range(4):
        d2 = (xx - xc) ** 2 + (yy - yc) ** 2
        win = (d2 <= (r_ap * r_ap)) & (sub > max(0.0, 1.5 * sky_std))
        if np.count_nonzero(win) < 3:
            win = d2 <= (r_ap * r_ap)
        weights = np.maximum(0.0, sub[win])
        w_sum = float(np.sum(weights))
        if w_sum <= 1e-12:
            break
        xc = float(np.sum(xx[win] * weights) / w_sum)
        yc = float(np.sum(yy[win] * weights) / w_sum)

    # Circular aperture photometry centered on sub-pixel (xc, yc)
    dist_c = np.hypot(xx - xc, yy - yc)
    ap_mask = dist_c <= r_ap
    n_ap = int(np.count_nonzero(ap_mask))
    n_sky = max(1, int(np.count_nonzero(annulus_mask)))
    ap_vals = sub[ap_mask]
    net_flux = float(np.sum(ap_vals))
    peak_net = float(np.max(ap_vals)) if ap_vals.size > 0 else 0.0

    # 2D Gaussian second-moment width -> FWHM = 2.35482 * sigma
    pos_w = np.maximum(0.0, ap_vals)
    pw_sum = float(np.sum(pos_w))
    if pw_sum > 1e-12:
        var_x = float(np.sum(((xx[ap_mask] - xc) ** 2) * pos_w) / pw_sum)
        var_y = float(np.sum(((yy[ap_mask] - yc) ** 2) * pos_w) / pw_sum)
        sigma_psf = math.sqrt(max(0.16, 0.5 * (var_x + var_y)))
        fwhm_px = 2.35482 * sigma_psf
    else:
        fwhm_px = 2.0

    # Formal CCD / aperture SNR (source photon noise + sky annulus background uncertainty)
    noise = math.sqrt(max(1e-12, abs(net_flux) + n_ap * (sky_std ** 2) * (1.0 + n_ap / n_sky)))
    snr = net_flux / noise if net_flux > 0.0 else 0.0

    return {
        "xc": xc,
        "yc": yc,
        "flux": max(0.0, net_flux),
        "peak": max(0.0, peak_net),
        "sky_med": sky_med,
        "sky_std": sky_std,
        "fwhm_px": fwhm_px,
        "r_ap": r_ap,
        "snr": snr,
    }
