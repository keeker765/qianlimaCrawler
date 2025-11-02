import json
import time
import dashscope
import asyncio
import pymysql
from pymysql.cursors import DictCursor
from tqdm import tqdm

dashscope.api_key = "sk-a502b56390664a90aa0daa32df5c068a"
intermediate_db_config = {
    'host': '47.104.174.42',
    'user': 'hospital_bid',
    'password': 'pSyY8KRDk6Ct8CmR',
    'database': 'hospital_bid',
    'cursorclass': DictCursor
}


def generation_messages(content: str):
    # 预定义示例响应
    qu1 = str({
        "project": "七台河市人民医院眼科门诊部分场地出租项目中标公告",
        "supplier": "七台河市桃山区亨得利眼镜店"
    })
    qu2 = str({
        "project": "视新BR-12系列电子支气管内窥镜",
        "supplier": "佳木斯市敏科威视科技发展有限公司"
    })
    qu3 = str({
        "project": "海南省万宁市人民医院医用试剂（第一批）入围遴选项目",
        "supplier": "海南秉文健康医疗有限公司"
    })
    qu4 = str({
        "project": "高效630*630*70",
        "supplier": "河南正净净化设备有限公司"
    })
    example1_response = json.dumps(
        {
            "project": "七台河市人民医院眼科门诊部分场地出租项目中标公告",
            "production": "场地出租",
            "type_code": 0,
            "type": "非狭义医疗产品",
        },
        ensure_ascii=False
    )
    example2_response = json.dumps(
        {
            "project": "视新BR-12系列电子支气管内窥镜",
            "production": "内窥镜",
            "type_code": 1,
            "type": "狭义医疗产品",
        },
        ensure_ascii=False
    )
    example3_response = json.dumps(
        {
            "project": "海南省万宁市人民医院医用试剂（第一批）入围遴选项目",
            "production": "医用试剂",
            "type_code": 1,
            "type": "狭义医疗产品",
        },
        ensure_ascii=False
    )
    example4_response = json.dumps(
        {
            "project": "高效630*630*70",
            "production": "空气净化器",
            "type_code": 0,
            "type": "非狭义医疗产品",
        },
    )
    return [
        {
            "role": "system",
            "content": f"""提取project中的产品名称，输出包含project，production， type_code， type数组的JSON。如果有多个产品名称，只输出第一个。如果没有产品名称，输出空字符串。
            project：项目名称(已知的)， production：产品名称(未知的)， type_code：产品类型代码(0代表非狭义医疗产品或1代表狭义医疗产品)， type：产品类型(非狭义医疗产品或狭义医疗产品)。
                示例：
                Q：{qu1}
                A：{example1_response}

                Q：{qu2}
                A：{example2_response}

                Q：{qu3}
                A：{example3_response}

                Q：{qu4}
                A：{example4_response}
        """
        },
        {
            "role": "user",
            "content": f"{content}",
        },
    ]


def get_not_extract_messages(limit=10000):
    connection = pymysql.connect(**intermediate_db_config)
    try:
        with connection.cursor() as cursor:
            sql = """
            SELECT idx, project, supplier 
            FROM `Bid and Tender Details Table3` 
            WHERE type = 10
            LIMIT %s;
            """
            cursor.execute(sql, (limit,))
            results = cursor.fetchall()
            return results
    except Exception as e:
        print(f"Error executing SQL: {e}")
    finally:
        connection.close()


def update_database(idxs, productions, type_codes):
    connection = pymysql.connect(**intermediate_db_config)
    try:
        with connection.cursor() as cursor:
            sql = """
            UPDATE `Bid and Tender Details Table3`
            SET production_1 = %s, type = %s
            WHERE idx = %s;
            """
            print(idxs[0], productions[0], type_codes[0])
            cursor.executemany(sql, [(production, type_code, idx) for production, type_code, idx in zip(productions, type_codes, idxs)])
            connection.commit()
    except Exception as e:
        print(f"Error updating database: {e}")
        connection.rollback()
    finally:
        connection.close()


async def get_extract_messages(project, supplier):
    messages = generation_messages(str({
        "project": project,
        "supplier": supplier
    }))
    try:
        response = await dashscope.AioGeneration.call(
            model="qwen-plus",
            messages=messages,
            result_format="message",
            response_format={'type': 'json_object'}
        )
        json_string = response.output.choices[0].message.content
    except Exception as e:
        print(f"Error: {e}")
        return {
            "production": "",
            "type_code": 10
        }
    pass
    return json.loads(json_string)


async def aio_get_extract_messages(projects, suppliers):
    tasks = []
    count = 0
    for project, supplier in tqdm(zip(projects, suppliers)):
        count += 1
        task = asyncio.create_task(get_extract_messages(project, supplier))
        await asyncio.sleep(0.05)
        tasks.append(task)

    results = await asyncio.gather(*tasks)
    productions = [result['production'] for result in results]
    type_codes = [result['type_code'] for result in results]
    success_ratio = sum(1 for num in type_codes if num != 10) / len(type_codes)
    print(f"成功提取{success_ratio * 100}%的产品名称， 总计{len(type_codes)}个项目")

    return productions, type_codes



if __name__ == "__main__":
    count = 0
    while True:
        count += 1
        print(f"第{count}次提取")
        results = get_not_extract_messages(limit=500)
        if not results:
            print("所有项目都已提取完成")
            break
        idxs = [result['idx'] for result in results]
        projects = [result['project'] for result in results]
        suppliers = [result['supplier'] for result in results]

        productions, type_codes = asyncio.run(aio_get_extract_messages(projects, suppliers))
        update_database(idxs, productions, type_codes)

