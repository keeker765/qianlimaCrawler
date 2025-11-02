import asyncio
import time
import pandas as pd
from asyncmy import create_pool
from asyncmy.cursors import DictCursor
import traceback

# 数据库连接配置 (保持不变)
db_config = {
    'host': '47.104.174.42',
    'user': 'hospital_bid',
    'password': 'pSyY8KRDk6Ct8CmR',
    'database': 'hospital_bid',
    'minsize': 5,
    'maxsize': 10
}

stop_word = ['消防', '复印', '空调', '冰箱', '暖箱', '打印机', '投影仪', '华为', '交换机', '垃圾', '设施', '利器盒',
             '改迁项目',
             '改造项目', '服务', '皮排椅', '改造工程', '热水袋', '排风', '塑杯', '水桶', '改造', '提升', '茶壶',
             '收纳罐', '麦克',
             '中药斗柜', '烤瓷炉', '电子床头卡', '电暖床', '电暖柜', '建设', '采暖', '达芬奇机器人', '电梯', '投影',
             '污水', '物流',
             '训练', "工程", "改造", "改造项目", "家具", '柜', '用品', '项目', '数码相机', '电子白板', '工作站',
             '复印纸', '体检系统',
             '洗手池', '物资', '电池', '桌', '车', '阀', "视频会议", "显示器", "一体机", "信息设备", "通风",
             "计算机",
             "塑料袋", "电源", "教学", "办公", "电子屏", "时钟", "管理系统", "棉纺织品", "信息系统", "办公", "网络",
             "胶片", "专用设备",
             "统计软件", "公司", "发票", "救治能力", "接口模块", "厨房", "布袋", "安检", "裂隙灯", "软件", "网络",
             "食堂", "食材", "墨盒", "袋", "金属探测器", "研究", "平台", "床", "维修", "系统", "保险", "房屋", "设备",
             "箱", "电站", "屏幕", "燃气", "灶具", "服装", "慰问品", "弯头", "燃油", "罐", "锅", "布", "显示屏", "客梯",
             "门禁", "机电",  "五金", "平板", "电视", "水", "纸", "硒鼓", "印刷", "液晶", "砖", "涂料", "排椅", "业务",
             "运输", "安装", "辅材", "管理", "税金", "售后", "联控", "沙发", "维保", "磁盘阵列", "科研仪器", "手术室", "奖品",
             "运动会", "栏杆", "装修", "装饰", "护栏", "钢材", "门窗", "钢绞线", "膨胀剂", "锚杆", "二三项", "栅栏", "套筒",
             "轨道材料", ]

keep_word = ["镜", "仪", '液', "剂", "牙科", "射线", "口腔", "胶囊", "丸", "血", "验光", "DR", "离心机", "心电",
             "负压吸引器", "诊断", "听力", "血压", "眼科", "输注", "输液", "输液器", "输液管", "输液泵", "输液器",
             "呼吸机", "DSA", "造影", "成像", "针灸", "核磁","CT","彩色多普勒", "彩超", "磁共振"]
batch_size = 5000  # 批次大小保持
all_keyword_results = []  # 全局变量存储所有关键词结果 (如果 save_binary_results 为 True)


async def process_batch_ids(batch_ids, pool, update_db=True, save_binary_results=False):
    """
    异步处理一个批次的 idx 列表的任务。
    """
    batch_start_time = time.time()
    processed_count_in_batch = 0
    updated_indices = []  # 初始化列表来存储更新的 idx

    if not batch_ids:
        print("Received empty batch_ids, nothing to process.")
        return 0, updated_indices  # 返回 updated_indices

    try:
        async with pool.acquire() as conn:
            async with conn.cursor(DictCursor) as cursor:
                # 使用 WHERE idx IN (...) 查询一个批次的数据
                sql_select_batch = f'''
                SELECT idx, production_1, `type` FROM `Bid and Tender Details Table3`
                WHERE production_1 IS NOT NULL
                AND production_1 != ''
                AND production_1 != '/'
                AND stage != ''
                AND idx IN ({','.join(['%s'] * len(batch_ids))})
                ORDER BY idx ASC
                '''
                await cursor.execute(sql_select_batch, batch_ids)
                batch_results = await cursor.fetchall()

                if not batch_results:
                    print(f'No results found for batch_ids: {batch_ids}')
                    return 0, updated_indices  # 返回 updated_indices

                df_batch = pd.DataFrame(batch_results)
                productions_batch = df_batch['production_1'].tolist()
                ids_batch = df_batch['idx'].tolist()
                existing_types_batch = df_batch['type'].tolist()

                keyword_types_batch = []
                for i, production in enumerate(productions_batch):
                    type_ = existing_types_batch[i]
                    for word in keep_word:
                        if word in production:
                            type_ = '1'
                            break
                    for word in stop_word:
                        if word in production:
                            type_ = '0'
                            break
                    keyword_types_batch.append(type_)

                if save_binary_results:
                    global all_keyword_results
                    for i, prod, type_ in zip(ids_batch, productions_batch, keyword_types_batch):
                        all_keyword_results.append({'idx': i, 'production_1': prod, 'keyword_type': type_})

                if update_db:
                    update_data = []
                    for i, predicted_type, existing_type in zip(ids_batch, keyword_types_batch,
                                                                existing_types_batch):
                        if str(predicted_type) != str(existing_type):
                            update_data.append((predicted_type, i))
                            updated_indices.append(i)  # 添加更新的 idx 到列表
                            print(f"Updated type for idx {i} to {predicted_type}")

                    if update_data:
                        sql_update = """UPDATE `Bid and Tender Details Table3`
                                     SET `type` = %s WHERE `idx` = %s"""
                        await cursor.executemany(sql_update, update_data)
                        await conn.commit()

                processed_count_in_batch = len(ids_batch)
                batch_time = time.time() - batch_start_time
                print(
                    f"Processed batch of {len(batch_ids)} ids in {batch_time:.2f}s, processed items: {processed_count_in_batch}")
                return processed_count_in_batch, updated_indices  # 返回 updated_indices

    except Exception as e:
        print(f"Error processing batch_ids {batch_ids}: {e}")
        traceback.print_exc()
        return 0, []  # 错误时返回空列表


async def producer(queue, pool, batch_size):
    """
    生产者协程，负责将批量的 idx 列表放入队列。
    """
    last_idx = 0
    total_produced_batches = 0
    try:
        async with pool.acquire() as conn:
            async with conn.cursor(DictCursor) as cursor:
                while True:
                    sql_select_ids_batch = f'''
                    SELECT idx FROM `Bid and Tender Details Table3`
                    WHERE production_1 IS NOT NULL
                    AND production_1 != ''
                    AND production_1 != '/'
                    AND stage != ''
                    AND idx > %s
                    ORDER BY idx ASC
                    LIMIT {batch_size}
                    '''
                    await cursor.execute(sql_select_ids_batch, (last_idx,))
                    id_results = await cursor.fetchall()
                    if not id_results:
                        print("Producer found no more idx to batch.")
                        break  # 没有更多数据了

                    batch_ids = [row['idx'] for row in id_results]
                    if not batch_ids:  # 再次检查，防止空批次
                        break

                    await queue.put(batch_ids)  # 将批量的 idx 放入队列
                    total_produced_batches += 1
                    last_idx = max(batch_ids)  # 更新 last_idx 为当前批次的最大 idx

        print(f"Producer finished adding {total_produced_batches} batches to queue.")

        # 放入 None 表示队列结束，通知消费者 (每个worker一个None)
        for _ in range(10):  # 假设有 10 个消费者
            await queue.put(None)

    except Exception as e:
        print(f"Producer error: {e}")
        traceback.print_exc()
    finally:
        pass  # Producer 不负责关闭连接池，由主函数负责


async def worker(queue, pool, update_db=True, save_binary_results=False):
    """
    消费者协程，从队列中获取批量的 idx 列表并处理。
    """
    processed_total_items = 0
    processed_batches = 0
    all_updated_indices = []  # 初始化列表来存储所有 worker 更新的 idx
    while True:
        batch_ids = await queue.get()
        if batch_ids is None:
            print("Worker received signal to stop.")
            queue.task_done()
            break  # 收到 None, 结束消费者协程
        try:
            processed_count, updated_indices_batch = await process_batch_ids(batch_ids, pool, update_db,
                                                                             save_binary_results)  # 获取 updated_indices
            processed_total_items += processed_count
            processed_batches += 1
            all_updated_indices.extend(updated_indices_batch)  # 累加更新的 idx
        except Exception as e:
            print(f"Worker error processing batch_ids {batch_ids}: {e}")
            traceback.print_exc()
        finally:
            queue.task_done()
    print(f"Worker finished, processed total items: {processed_total_items} in {processed_batches} batches.")
    return processed_total_items, all_updated_indices  # 返回 all_updated_indices


async def predict_and_update_code_queue_batched_ids(update_db=True, save_binary_results=False, num_workers=10,
                                                    batch_size=5000):
    """
    主函数，使用队列和多消费者模式，队列任务为批量 idx 列表。
    """
    global all_keyword_results
    start_time = time.time()
    total_processed_count = 0
    all_updated_indices_final = []  # 初始化列表来存储所有 worker 更新的 idx

    queue = asyncio.Queue()

    try:
        pool = await create_pool(**db_config)
        print("Database connection pool created successfully.")

        # 启动生产者，生产者现在需要 batch_size 参数
        producer_task = asyncio.create_task(producer(queue, pool, batch_size))

        # 启动多个消费者
        worker_tasks = [
            asyncio.create_task(worker(queue, pool, update_db, save_binary_results))
            for _ in range(num_workers)
        ]

        # 等待生产者完成生产任务
        await producer_task

        # 等待队列中所有任务完成 (消费者完成)
        await queue.join()

        # 等待所有消费者协程结束
        worker_results = await asyncio.gather(*worker_tasks)
        total_processed_count = sum([result[0] for result in worker_results])  # 累加 processed items
        for result in worker_results:  # 收集所有 worker 返回的 updated_indices
            all_updated_indices_final.extend(result[1])

        if save_binary_results:
            pd.DataFrame(all_keyword_results).to_csv('all_keyword_results_queue_batch_ids.csv', index=False)
            print(f"All keyword results saved to all_keyword_results_queue_batch_ids.csv")

        # 保存 updated idx 到 txt 文件
        if update_db:  # 只有当 update_db 为 True 时才保存 updated idx
            with open('updated_indices.txt', 'w') as f:
                for idx in all_updated_indices_final:
                    f.write(str(idx) + '\n')
            print(f"Updated indices saved to updated_indices.txt")

    except Exception as e:
        print(f"Error in main function: {e}")
        traceback.print_exc()

    finally:
        if 'pool' in locals():
            await pool.close()
        total_time = (time.time() - start_time) / 60
        print(f"Total processing time: {total_time:.2f} min, Total processed rows: {total_processed_count}")


async def main():
    await predict_and_update_code_queue_batched_ids(update_db=True, save_binary_results=False, num_workers=10,
                                                    batch_size=5000)


if __name__ == "__main__":
    asyncio.run(main())
