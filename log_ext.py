import logging
import time
import traceback
from functools import wraps
from logging.handlers import RotatingFileHandler

from flask import request


def setup_logging():
    # 创建日志文件
    log_file = 'flask_requests.log'

    # 设置日志格式
    log_format = '%(asctime)s - %(levelname)s - %(message)s'

    # 设置日志处理器（按文件大小滚动，最大 10MB，保留 5 个备份）
    handler = RotatingFileHandler(log_file, maxBytes=1024 * 1024)
    handler.setFormatter(logging.Formatter(log_format))

    # 配置根日志记录器
    logging.basicConfig(level=logging.INFO, handlers=[handler])

def log_request(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            # 记录请求开始时间
            start_time = time.time()

            # 记录请求信息
            request_info = {
                "path": request.path,
                "method": request.method,
                "args": request.args.to_dict(),
                "form": request.form.to_dict(),
                "json": request.get_json(silent=True),
                "headers": dict(request.headers)
            }

            # 打印请求信息
            print("===== 请求信息 =====")
            print(f"路径: {request_info['path']}")
            print(f"方法: {request_info['method']}")
            print(f"查询参数: {request_info['args']}")
            print(f"表单数据: {request_info['form']}")
            print(f"JSON 数据: {request_info['json']}")
            print(f"请求头: {request_info['headers']}")
            print("====================")

            # 记录请求日志
            logging.info(f"请求开始: {request_info}")

            # 调用原始函数
            response = func(*args, **kwargs)

            # 记录请求结束时间
            end_time = time.time()
            elapsed_time = end_time - start_time

            # 打印响应信息
            print("===== 响应信息 =====")
            print(f"状态码: {response.status_code}")
            print(f"响应内容: {response.get_data(as_text=True)}")  # 获取响应内容并解码为文本
            print(f"耗时: {elapsed_time:.4f} 秒")
            print("====================")

            # 记录响应日志
            logging.info(f"响应内容: {response.get_data(as_text=True)}")
            logging.info(f"请求结束: 状态码={response.status_code}, 耗时={elapsed_time:.4f} 秒")

            return response

        except Exception as e:
            # 记录错误日志（包括 traceback 信息）
            error_traceback = traceback.format_exc()  # 获取完整的 traceback 信息
            logging.error(f"请求处理失败: 错误信息={str(e)}\nTraceback:\n{error_traceback}")

            # 重新抛出异常，确保调用方能够处理
            raise

    return wrapper