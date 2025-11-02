import os
from datetime import datetime
import numpy as np
import random
import requests
from urllib.parse import quote
import time
import pandas as pd


def clean_location(location):
    ret = location.split('-')
    if len(ret) == 1:
        ret = ret[0] + ',' + ''
    else:
        ret = ret[0] + ',' + ret[1]
    return ret


def pipei(project, goods_list):
    #如果project中出现goods_list中的字符串，则最多返回3个元素
    ret = ""
    count = 0
    for i in range(len(goods_list)):
        if goods_list[i] in project:
            count += 1
            if count == 3:
                ret += (goods_list[i])
                break
            else:
                ret += (goods_list[i] + ',')
    return ret


x_token = ["baa7dcaf-0a52-49be-95f7-010ee15f2ce4"]
df = pd.read_csv('../Hospital_Bid_Count.csv')
hospital_list = df['hospital_name'].tolist()
goods = pd.read_excel('./产品.xlsx')
goods_list = np.array(goods['产品'])

count = 0
columns = [
    'year', 'month', 'day', 'stage', 'project', 'purchase',
    'supplier', 'location_p', 'location_c', 'amount',
    'production_1', 'production_2', 'production_3'
]
today = datetime.today().strftime('%Y-%m-%d')
for name in hospital_list:
    print(f"正在爬取 {name} 的信息")

    # 文件路径
    save_name = f"{name}.csv"
    save_name_location = f"./{today}/{save_name}"

    # 创建目录（如果不存在）
    os.makedirs(f"./{today}/", exist_ok=True)

    # 模拟爬取数据（替换为实际数据）
    data = []

    url = 'https://search.vip.qianlima.com/rest/enterprise/enterprise/companySearch'
    params = {
        'keyword': name,
        '_': str(int(time.time() * 1000))
    }
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0',
        'x-auth-token': x_token[random.randint(0, len(x_token)-1)]
    }
    try:
        response = requests.get(url=url, headers=headers, params=params)
        if response.status_code != 200:
            print("请求失败，状态码：", response.status_code)
            print("响应内容：", response.text)
            continue
        elif response.json()['msg'] == "招中标记录数量为0":
            print(name + "无招标信息")
            continue
        else:
            companyName = response.json()['data']['companyNameEncrypt']
            # print(companyName)
            tenderCount = response.json()['data']['tenderCount']
            # print(tenderCount)
            number = int(tenderCount) // 20 + 1
            # print(number)
            for page in range(1, number):
                count += 1
                ti = count % len(x_token)
                url = 'https://detail.vip.qianlima.com/rest/enterprise/enterprise/competitiveness/information/list'
                params = {
                    'type': '0',
                    'year': '1',
                    'keywords': None,
                    'progid': None,
                    'provinceIds': None,
                    'pageNo': str(page),
                    'pageSize': '20',
                    'companyName': companyName,
                    '_': str(int(time.time() * 1000))
                }

                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0',
                    'x-auth-token': x_token[ti]
                }

                response = requests.get(url=url, headers=headers, params=params)
                if response.status_code != 200:
                    print("请求失败，状态码：", response.status_code)
                    print("响应内容：", response.text)
                    continue

                data = response.json()['data']['dataList']
                # 创建空列表存储数据
                data_list = []

                for item in data:
                    # 处理时间字段（假设 clean_time 返回格式如 "2023-05-20"）
                    time_str = item['updateTime']
                    year, month, day = time_str.split('-')  # 拆分为年月日

                    # 处理类型字段（stage）
                    period_list = ['公告', '预告', '变更', '结果']
                    stage = period_list[int(item['progId'])]

                    # 处理地区字段（假设 clean_location 返回 "省份,城市"）
                    location = item['areaStr'].split('-')
                    location_p = location[0]  # 省份
                    location_c = location[1] if len(location) == 2 else None  # 城市

                    # 处理匹配结果（假设 pipei 返回列表形式如 ["产品1", "产品2", "产品3"]）
                    match_result = pipei(item['title'], goods_list)
                    production_1 = match_result[0] if len(match_result) > 0 else ''
                    production_2 = match_result[1] if len(match_result) > 1 else ''
                    production_3 = match_result[2] if len(match_result) > 2 else ''

                    # 构建数据行
                    row = {
                        'year': year,
                        'month': month,
                        'day': day,
                        'stage': stage,
                        'project': item['title'].replace(',', '-'),
                        'purchase': item['zhaobiaoUnit'],
                        'supplier': item['zhongbiaoUnit'],
                        'location_p': location_p,
                        'location_c': location_c,
                        'amount': float(item['biddingAmountNumber']) + float(item['budgetAmountNumber']),
                        'production_1': production_1,
                        'production_2': production_2,
                        'production_3': production_3
                    }

                    data_list.append(row)

                # 转换为 DataFrame 并指定列顺序
                df = pd.DataFrame(data_list, columns=columns)

                # 检查文件是否存在以决定是否写入表头
                if os.path.exists(save_name_location):
                    # 追加模式且不写入表头
                    df.to_csv(
                        save_name_location,
                        index=False,
                        encoding='utf-8-sig',
                        mode='a',
                        header=False
                    )
                else:
                    # 新建文件且写入表头
                    df.to_csv(
                        save_name_location,
                        index=False,
                        encoding='utf-8-sig',
                        mode='w',
                        columns=columns  # 显式指定列顺序
                    )

                print(f"数据已成功追加到 {save_name_location}")
                print("----------------------------")
                print(name + '第' + str(page) + '页爬取成功')
                print("----------------------------")
                if count > 10000:
                    count -= 10000
                print(count)
                time.sleep(1)
    except:
        time.sleep(2)
        print(str(name) + "机子报错滑块了")
        count += 1
    finally:
        pass

