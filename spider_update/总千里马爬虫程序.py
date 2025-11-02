import numpy as np
import random
import requests
from urllib.parse import quote
import time
import pandas as pd


def clean_time(time):
    ret = time.split('-')
    ret = ret[0] + ',' + ret[1] + ',' + ret[2]
    return ret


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


x_token = ["86af86b0-4c52-4b87-97e3-6e7f8198e736", "ba8a04ce-2d9b-414d-9b15-cfdbef4d185a",
           "e290a838-e7bd-499e-8a3c-a90521b4cb40", "459d57f2-442c-4301-805f-1d16f12b225e",
           "5a939490-6451-4df9-8b8d-81d08fe5580a"]
df = pd.read_csv('Hospital_Bid_Count.csv')
print(df)
hospital_list = df['hospital_name'].tolist()
print(hospital_list)
goods = pd.read_excel('产品.xlsx')
goods_list = np.array(goods['产品'])
print(goods_list)
count = 0
for name in hospital_list:
    print("正在爬取" + name + "的信息")
    save_name = name + '.csv'
    save_name_location = './10月25日/' + save_name
    with open(save_name_location, 'a+', encoding='utf-8-sig', newline='') as fp:
        fp.write(
            'year,montyh,day,stage,project,purchase,supplier,location_p,location_c,amount,production_1,production_2,production_3\n')
    # 编码后的 URL
    encoded_url = quote(name)

    print(encoded_url)

    url = 'https://search.vip.qianlima.com/rest/enterprise/enterprise/companySearch'
    params = {
        'keyword': name,
        '_': str(int(time.time() * 1000))
    }
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0',
        'x-auth-token': x_token[random.randint(0, 4)]
    }  #另一个token：74b03aed-29e8-4e0e-98a8-a9f0a4475e5e
    try:

        response = requests.get(url=url, headers=headers, params=params)
        print(response.json())
        companyName = response.json()['data']['companyNameEncrypt']
        # print(companyName)
        tenderCount = response.json()['data']['tenderCount']
        # print(tenderCount)
        number = int(tenderCount) // 20 + 1
        # print(number)
        for page in range(1, number):
            count += 1
            ti = count % 6
            url = 'https://detail.vip.qianlima.com/rest/enterprise/enterprise/competitiveness/information/list'
            params = {
                'type': '0',
                'year': '0',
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
            print(response)
            print(response.json())
            data = response.json()['data']['dataList']
            for i in range(len(data)):
                period = ['公告', '预告', '变更', '结果']
                print(data[i]['updateTime'])
                print(data[i]['areaStr'])
                print(data[i]['zhaobiaoUnit'])
                temp = clean_time(data[i]['updateTime']) + ',' + period[int(data[i]['progId'])] + ',' + data[i][
                    'title'].replace(',', '-') + ',' + data[i]['zhaobiaoUnit'] + ',' + data[i][
                           'zhongbiaoUnit'] + ',' + clean_location(data[i]['areaStr']) + ',' + str(
                    float(data[i]['biddingAmountNumber']) + float(data[i]['budgetAmountNumber'])) + ',' + pipei(
                    data[i]['title'], goods_list)
                with open(save_name_location, 'a+', encoding='utf-8-sig', newline='') as fp:
                    fp.write(temp + '\n')
                    print(temp + '的信息爬取成功')
            print("----------------------------")
            print(name + '第' + str(page) + '页爬取成功')
            print("----------------------------")
            if count > 10000:
                count -= 10000
            print(count)
            time.sleep(1)
    except:
        print(name + "无招标信息")
        time.sleep(2)
        #将name写入一个无招标信息的excel
        with open("无招标信息的医院名单", 'a+', encoding='utf-8-sig', newline='') as fp:
            fp.write(name + "\n")
        print(str(ti) + "机子报错滑块了")
        count += 1
