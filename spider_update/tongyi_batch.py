import os
import json
import time
from pathlib import Path

import dashscope
import pymysql
from pymysql.cursors import DictCursor
from openai import OpenAI
from langchain_community.embeddings import DashScopeEmbeddings
from langchain_chroma import Chroma
from tongyi_app2 import prompt_template

# 初始化知识库
def init_knowledge_base():
    embeddings = DashScopeEmbeddings()
    db = Chroma(
        persist_directory="./chroma_db",
        embedding_function=embeddings
    )
    return db

# 配置信息
dashscope.api_key = "sk-e8d65c964f184996813cc9e8c663dfcb"
intermediate_db_config = {
    'host': '47.104.174.42',
    'user': 'hospital_bid',
    'password': 'pSyY8KRDk6Ct8CmR',
    'database': 'hospital_bid',
    'cursorclass': DictCursor
}

client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1"
)

BATCH_SIZE = 5000
JSONL_DIR = "batch_files/"
KNOWLEDGE_DB = init_knowledge_base()

def get_unprocessed_data(limit=BATCH_SIZE):
    connection = pymysql.connect(**intermediate_db_config)
    try:
        with connection.cursor() as cursor:
            sql = """
            SELECT idx, project, supplier 
            FROM `Bid and Tender Details Table3` 
            WHERE project != '' AND production_1 = ''
            LIMIT %s
            """
            cursor.execute(sql, (limit,))
            return cursor.fetchall()
    finally:
        connection.close()

def generate_jsonl_file(data):
    os.makedirs(JSONL_DIR, exist_ok=True)
    file_path = f"{JSONL_DIR}/batch_{int(time.time())}.jsonl"

    with open(file_path, 'w') as f:
        for item in data:
            project = item['project']
            supplier = item['supplier']
            idx = item['idx']

            # 动态检索context
            docs = KNOWLEDGE_DB.similarity_search(project, k=3)
            context = "\n".join([doc.page_content for doc in docs])

            # 构建完整system_prompt
            system_prompt = prompt_template.format(context=context)

            user_query = json.dumps({
                "project": project,
                "supplier": supplier
            })

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_query}
            ]

            request = {
                "custom_id": str(idx),
                "method": "POST",
                "url": "/v1/chat/completions",
                "body": {
                    "model": "qwen-plus",
                    "messages": messages
                }
            }

            f.write(json.dumps(request, ensure_ascii=False) + '\n')
    return file_path

def submit_and_process_batch(data):
    file_path = generate_jsonl_file(data)
    input_file_id = client.files.create(file=Path(file_path), purpose="batch").id
    batch = client.batches.create(
        input_file_id=input_file_id,
        endpoint="/v1/chat/completions",
        completion_window="24h"
    )

    status = "in_progress"
    while status not in ["completed", "failed"]:
        time.sleep(30)
        batch_info = client.batches.retrieve(batch.id)
        status = batch_info.status

    if status == "completed":
        process_results(batch_info.output_file_id)
    else:
        print(f"Batch {batch.id} failed")

def process_results(output_file_id):
    content = client.files.content(output_file_id)
    with open("result.jsonl", "wb") as f:
        f.write(content.content)

    data_to_update = []
    with open("result.jsonl", "r") as f:
        for line in f:
            result = json.loads(line)
            idx = int(result['custom_id'])
            answer = result['response']['body']['choices'][0]['message']['content']
            parsed = json.loads(answer)
            data_to_update.append({
                'idx': idx,
                'production': parsed.get('production', ''),
                'type_code': parsed.get('type_code', 10),
                'code': parsed.get('编码', None)
            })

    update_database(data_to_update)

def update_database(data_batch):
    connection = pymysql.connect(**intermediate_db_config)
    try:
        with connection.cursor() as cursor:
            for item in data_batch:
                sql = """
                UPDATE `Bid and Tender Details Table3`
                SET production_1 = %s, type = %s, code = %s
                WHERE idx = %s
                """
                cursor.execute(sql, (
                    item['production'],
                    "狭义医疗产品" if item['type_code'] == 1 else "非狭义医疗产品",
                    item['code'],
                    item['idx']
                ))
            connection.commit()
    finally:
        connection.close()

def execute_main():
    while True:
        data = get_unprocessed_data(BATCH_SIZE)
        if not data:
            print("No more data to process")
            break

        print(f"Processing batch of {len(data)} items")
        submit_and_process_batch(data)

if __name__ == '__main__':
    execute_main()
