"""Cache utilities for calculation results."""

from __future__ import annotations

import pickle


class CheckCash:
    @staticmethod
    def check(input_list, key_list):
        for i, item in enumerate(input_list):
            if item[0] == key_list:
                return True, i
        return False, None


class Store:
    def __init__(self, param):
        self.param = param


def save_object(obj, filename: str = "Cash.pickle"):
    try:
        with open(filename, "wb") as f:
            pickle.dump(obj, f, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception as ex:
        print("Error during pickling object (Possibly unsupported):", ex)


def load_object(filename: str = "Cash.pickle"):
    try:
        with open(filename, "rb") as f:
            return pickle.load(f)
    except Exception as ex:
        print("Error during unpickling object (Possibly unsupported):", ex)
        return None
