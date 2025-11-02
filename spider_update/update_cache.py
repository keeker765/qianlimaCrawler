import pandas as pd
import queue
import threading
import requests
from time import sleep
import time


BASE_URL = "http://117.72.40.137:5125"

def update_database(hospital_names):
    interfaces1 = [
        "/currentProductions",
        "/newProducts",
        "/popularProducts",
        "/strongDistributors",
        "/newDistributors",
    ]
    interfaces2 = [
        "/powerfulDistributors",
    ]
    interfaces3 = [
        "/productionDemandAnalysis",
        "/productionAdmissionAnalysis",
        "/equipmentReplacementAnalysis"
    ]
    urls1 = [
        f"{BASE_URL}{interface}?hospital_name={hospital_name}&pd_type={pd_type}"
        for interface in interfaces1
        for hospital_name in hospital_names
        for pd_type in ["0", "1"]
    ]
    urls2 = [
        f"{BASE_URL}{interface}?hospital_name={hospital_name}&pd_type={pd_type}"
        for interface in interfaces2
        for hospital_name in hospital_names
        for pd_type in ["0", "1"]
    ]
    urls3 = [
        f"{BASE_URL}{interface}?hospital_name={hospital_name}"
        for interface in interfaces3
        for hospital_name in hospital_names
    ]
    urls = urls1 + urls2 + urls3 # 合并所有URL
    cut_point = 0
    urls = urls[cut_point:]

    MAX_THREADS = 40  # 最大并发线程数
    task_queue = queue.Queue(maxsize=100)

    # 全局变量：任务计数器和锁
    completed_tasks = 0
    task_lock = threading.Lock()
    total_tasks = len(urls)
    start_time = None  # 初始化为None，在main中赋值

    def producer(urls):
        """生产者：将URL放入队列"""
        global start_time
        start_time = time.time()  # 记录任务开始时间
        for url in urls:
            while task_queue.full():
                sleep(0.1)  # 队列满时短暂等待
            task_queue.put(url)
        print("生产者完成，所有URL已放入队列")

    def consumer():
        """消费者：从队列获取URL并执行请求"""
        global completed_tasks
        while True:
            try:
                url = task_queue.get(block=True, timeout=1)
                if url is None:
                    break  # 接收终止信号
                try:
                    response = requests.get(url, timeout=40)
                    print(f"成功访问 {url}，状态码：{response.status_code}")
                except Exception as e:
                    print(f"访问 {url} 失败：{str(e)}")
                finally:
                    with task_lock:
                        completed_tasks += 1  # 更新已完成任务数
                    task_queue.task_done()
            except queue.Empty:
                continue

    def progress_reporter():
        """进度报告线程：定期输出进度和剩余时间预估"""
        global start_time, total_tasks
        while True:
            with task_lock:
                current = completed_tasks
            elapsed = time.time() - start_time
            if current == 0:
                remaining = 0
            else:
                remaining = (elapsed / current) * (total_tasks - current)
            print("\n" * 50)
            print(
                f"已完成：{current}/{total_tasks}，"
                f"耗时：{elapsed:.1f}s，"
                f"剩余时间预估：{remaining/60:.1f}m"
            )
            # 当所有任务完成时退出
            if current >= total_tasks:
                break
            time.sleep(1)  # 每秒更新一次

    def main():
        # 启动生产者线程
        producer_thread = threading.Thread(target=producer, args=(urls,))
        producer_thread.start()

        # 启动进度报告线程
        progress_thread = threading.Thread(target=progress_reporter)
        progress_thread.start()

        # 启动消费者线程
        consumers = []
        for _ in range(MAX_THREADS):
            t = threading.Thread(target=consumer)
            t.start()
            consumers.append(t)

        # 等待生产者完成
        producer_thread.join()

        # 等待队列清空
        task_queue.join()

        # 通知所有消费者线程退出
        for _ in range(MAX_THREADS):
            task_queue.put(None)

        # 等待所有消费者线程结束
        for t in consumers:
            t.join()

        # 等待进度报告线程结束
        progress_thread.join()

        print("所有任务完成！总耗时：{:.1f}s".format(time.time() - start_time))

    main()

if __name__ == "__main__":
    update_database(hospital_names=["北京协和医院"])
