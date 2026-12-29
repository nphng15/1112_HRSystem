"""Khóa nạp mô hình dùng chung cho cả tiến trình.

transformers tạm sửa trạng thái toàn cục của PyTorch trong lúc nạp. Hai luồng nạp cùng lúc sẽ nhận tensor "meta"
không có dữ liệu, và mọi lần nạp sau đó cũng hỏng cho tới khi khởi động lại.
"""
import functools
import threading

_LOCK = threading.RLock()


def exclusive_load(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with _LOCK:
            return fn(*args, **kwargs)
    return wrapper
