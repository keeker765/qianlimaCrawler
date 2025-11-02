import asyncio
import functools
import json
import random
import dashscope
from http import HTTPStatus
from lightgbm import LGBMClassifier
from sklearn.model_selection import cross_val_score
import joblib
import numpy as np
from tqdm import tqdm



def retry_with_exponential_backoff(
    func,
    initial_delay: float = 1,
    exponential_base: float = 2,
    jitter: bool = True,
    max_retries: int = 20,
    errors: tuple = (Exception,),
):
    """Retry a function with exponential backoff."""

    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        num_retries = 0
        delay = initial_delay

        while True:
            try:
                return await func(*args, **kwargs)
            except errors as e:
                num_retries += 1
                if num_retries > max_retries:
                    raise Exception(
                        f"Max retries exceeded ({max_retries}) for function {func.__name__}"
                    ) from e

                delay *= exponential_base * (1 + jitter * random.random())
                print(f"Retry {num_retries}/{max_retries} for {func.__name__}, waiting {delay:.2f} seconds... error: {e}")
                await asyncio.sleep(delay)

    return wrapper


class ProductClassifier:
    def __init__(self):
        self.classifier = None
        dashscope.api_key = 'sk-01696b34b48a47af8f6254fd19b1a153'
        # with open('./data/train_dict.json', 'r', encoding='utf-8') as f:
        #     self.train_dict = json.load(f)
        with open(r'C:\Users\Administrator\Desktop\classifier\data\coding_corresponding.json', 'r', encoding='utf-8') as f:
            self.product_responding_dict = json.load(f)
        with open(r'C:\Users\Administrator\Desktop\classifier\data\first_level.json', 'r', encoding='utf-8') as f:
            self.first_level_dict = json.load(f)
        with open(r'C:\Users\Administrator\Desktop\classifier\data\second_level.json', 'r', encoding='utf-8') as f:
            self.second_level_dict = json.load(f)
        with open(r'C:\Users\Administrator\Desktop\classifier\data\third_level.json', 'r', encoding='utf-8') as f:
            self.third_level_dict = json.load(f)
        self.embeddings_cache = {} # 添加 embeddings 缓存

    @retry_with_exponential_backoff
    async def get_embeddings(self, texts, batch_size=20, max_calls_per_minute=100):
        # 检查缓存
        uncached_texts = []
        cached_embeddings = []
        for text in texts:
            if text in self.embeddings_cache:
                cached_embeddings.append(self.embeddings_cache[text])
            else:
                uncached_texts.append(text)

        new_embeddings = []
        if uncached_texts: # 只有当有未缓存的 text 时才调用 API
            total_calls = 0
            start_time = asyncio.get_event_loop().time()
            # 为循环添加进度条
            for i in tqdm(range(0, len(uncached_texts), batch_size), desc="获取嵌入向量"):
                if total_calls >= max_calls_per_minute:
                    elapsed_time = asyncio.get_event_loop().time() - start_time
                    if elapsed_time < 60:
                        await asyncio.sleep(60 - elapsed_time)
                        print(f'等待了{60 - elapsed_time}')
                    total_calls = 0
                    start_time = asyncio.get_event_loop().time()

                batch_texts = uncached_texts[i:i + batch_size]
                input_ = [{'text': text} for text in batch_texts]
                resp = dashscope.MultiModalEmbedding.call(
                    model="multimodal-embedding-v1",
                    input=input_
                )
                if resp.status_code == HTTPStatus.OK:
                    batch_embeddings = [embedding['embedding'] for embedding in resp.output['embeddings']]
                    new_embeddings.extend(batch_embeddings)
                    total_calls += 1
                    # 更新缓存
                    for text, embedding in zip(batch_texts, batch_embeddings):
                        self.embeddings_cache[text] = embedding # 缓存 embedding
                else:
                    raise Exception(f"API 调用失败，状态码: {resp.status_code}, 错误信息: {resp.message}")

        return cached_embeddings + new_embeddings # 返回缓存的和新获取的 embeddings

    async def evaluate(self, X_test, y_test):
        if isinstance(self.classifier, LGBMClassifier):
            y_pred = self.classifier.predict(X_test)
        else:
            y_pred = self.classifier.predict(X_test)

        accuracy = np.mean(y_pred == y_test)
        print(f"Test Accuracy: {accuracy}")
        return accuracy

    async def cross_validate(self, X, y, cv=5):
        scores = cross_val_score(self.classifier, X, y, cv=cv, scoring='accuracy')
        print(f"Cross-validation mean score: {scores.mean()}")
        return scores.mean()

    async def predict(self, texts):
        embeddings = await self.get_embeddings(texts)
        return await self.predict_with_embeddings(embeddings) # 调用 predict_with_embeddings

    async def predict_with_embeddings(self, embeddings): # 新增 predict_with_embeddings 方法，接收 embeddings
        if isinstance(self.classifier, LGBMClassifier):
            X_pred = np.array(embeddings)
        else:
            X_pred = embeddings

        y_pred = self.classifier.predict(X_pred)
        return y_pred


    async def predict_proba(self, texts):
        embeddings = await self.get_embeddings(texts)
        return await self.predict_proba_with_embeddings(embeddings) # 调用 predict_proba_with_embeddings

    async def predict_proba_with_embeddings(self, embeddings): # 新增 predict_proba_with_embeddings 方法，接收 embeddings
        if isinstance(self.classifier, LGBMClassifier):
            X_pred = np.array(embeddings)
        else:
            X_pred = embeddings

        proba_pred = self.classifier.predict_proba(X_pred)
        return proba_pred


    def load_model(self, filename):
        self.classifier = joblib.load(filename)
        print(f'模型加载完成,file_name{filename}')
        return self


if __name__ == "__main__":
    pc = ProductClassifier()
    pc.load_model("../model/first_level/lightgbm_first_level_product_classifier_model.joblib")
    x = ['氩气控制器"', '一次性毛囊提取套件', '口腔综合治疗椅', '微生物试剂']
    predict_res = asyncio.run(pc.predict(x))
    for i in range(len(x)):
        print(f'{x[i]}:{predict_res[i]}:{pc.first_level_dict[predict_res[i]]}')
    asyncio.run(
        ProductClassifier().get_embeddings(['氩气控制器', '一次性毛囊提取套件', '口腔综合治疗椅', '微生物试剂']))