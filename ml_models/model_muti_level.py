import json
import os
import asyncio
import pandas as pd
import sklearn
from app.base_model import ProductClassifier

first_level_model = ProductClassifier().load_model(
    r'C:\Users\Administrator\Desktop\classifier\model\first_level\lightgbm_first_level_product_classifier_model.joblib')

second_level_model_dict = {}
for model_file in os.listdir(r'C:\Users\Administrator\Desktop\classifier\model\second_level'):
    if model_file.endswith('.joblib'):
        model_path = os.path.join(r'C:\Users\Administrator\Desktop\classifier\model\second_level', model_file)
        second_level_model = ProductClassifier().load_model(model_path)
        second_level_code = model_file.split('_')[1]
        second_level_model_dict[second_level_code] = second_level_model
del second_level_model, second_level_code

third_level_model_dict = {}
for model_file in os.listdir(r'C:\Users\Administrator\Desktop\classifier\model\third_level'):
    if model_file.endswith('.joblib'):
        model_path = os.path.join(r'C:\Users\Administrator\Desktop\classifier\model\third_level', model_file)
        third_level_model = ProductClassifier().load_model(model_path)
        third_level_code = model_file.split('_')[2]
        third_level_model_dict[third_level_code] = third_level_model
del third_level_model, third_level_code

with open(r'C:\Users\Administrator\Desktop\classifier\data\coding_corresponding.json', 'r', encoding='utf-8') as f:
    product_responding_dict = json.load(f)


class _First_level_Classifier:
    def __init__(self):
        self.classifier = first_level_model

    async def get_second_level_model(self, texts: str, embeddings=None):  # 添加 embeddings 参数
        if embeddings is None:
            second_level_codes = await self.classifier.predict(texts)
        else:
            second_level_codes = await self.classifier.predict_with_embeddings(embeddings)  # 使用 embedding 预测
        second_level_models = [second_level_model_dict[second_level_code] for second_level_code in second_level_codes]

        # 得到第二层模型
        return second_level_codes, second_level_models


class _Second_level_Classifier:
    def __init__(self, second_level_models):
        self.classifiers = second_level_models

    async def get_third_level_model(self, texts: str, embeddings=None):  # 添加 embeddings 参数
        third_level_codes = []
        third_level_models = []
        # embeddings 应该是一个列表的列表, 每个子列表对应一个 text 的 embedding
        if embeddings is None:
            embeddings_iter = [None] * len(texts)  # 如果没有 embeddings, 就传 None
        else:
            embeddings_iter = embeddings

        for i in range(len(texts)):
            print(texts[i])
            if embeddings_iter[i] is None:
                _third_level_code = await self.classifiers[i].predict([texts[i]])  # 使用 text 预测
            else:
                _third_level_code = await self.classifiers[i].predict_with_embeddings(
                    [embeddings_iter[i]])  # 使用 embedding 预测
            _third_level_code = _third_level_code[0]
            _third_level_model = third_level_model_dict[_third_level_code]
            third_level_codes.append(_third_level_code)
            third_level_models.append(_third_level_model)

        return third_level_codes, third_level_models


class Three_level_Classifier:
    def __init__(self):
        self.first_level_codes = None
        self.second_level_codes = None

    async def get_codes(self, texts, embeddings=None):  # 添加 embeddings 参数
        if embeddings is None:
            first_level_codes, second_level_models = \
                await _First_level_Classifier().get_second_level_model(texts)
        else:
            first_level_codes, second_level_models = \
                await _First_level_Classifier().get_second_level_model(texts, embeddings=embeddings)  # 传递 embeddings

        second_level_codes, third_level_models = \
            await _Second_level_Classifier(second_level_models).get_third_level_model(texts,
                                                                                      embeddings=embeddings)  # 传递 embeddings

        codes = []
        print('------------------')
        for i in range(len(texts)):
            try:
                if embeddings is None:
                    code = await third_level_models[i].predict(texts[i])  # 使用 text 预测
                else:
                    code = await third_level_models[i].predict_with_embeddings([embeddings[i]])  # 使用 embedding 预测
                code = code[0]
            except sklearn.exceptions.NotFittedError:
                print(f'没有找到三级分类模型，使用二级分类模型,code:{second_level_codes[i]}')
                code = second_level_codes[i].ljust(7, '0')
            codes.append(code)

        self.first_level_codes = first_level_codes
        self.second_level_codes = second_level_codes

        multi_levels = []
        for i, code in enumerate(codes):
            try:
                p = product_responding_dict[code]
            except KeyError:
                code = str(int(code))
                if code.startswith('1'):
                    code = code[:6] + '1'
                    p = product_responding_dict[code]
                    codes[i] = code
                else:
                    raise
            finally:
                multi_levels.append(p)

        return codes, multi_levels


if __name__ == '__main__':

    国内医疗器械备案df = pd.read_csv(r'C:\Users\Administrator\Desktop\classifier\data\多分类\国内医疗器械备案.csv', encoding='gbk')
    国内医疗器械备案df.drop_duplicates(subset=['qxmc'], inplace=True)
    国内医疗器械备案df['qxmc'] = 国内医疗器械备案df['qxmc'].dropna()
    国内医疗器械备案list = 国内医疗器械备案df['qxmc'].tolist()
    print(国内医疗器械备案df['qxmc'].isnull().sum())
    codes, levels = asyncio.run(Three_level_Classifier().get_codes(国内医疗器械备案list))
    国内医疗器械备案df['codes'] = codes
    国内医疗器械备案df['levels'] = levels
    国内医疗器械备案df.to_csv(r'C:\Users\Administrator\Desktop\classifier\data\多分类\国内医疗器械备案分类.csv', encoding='gbk')

