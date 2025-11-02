import requests
import json
from dashscope import Generation
import dashscope
import datetime
from flask import Flask
from flask_restful import Resource, reqparse, Api,fields, marshal_with

# 千问大模型和博查搜索的调用分别在qwen_call和bocha_web_search中实现。
# 剩余函数的功能为实现将数据封装成与前端约定的数据格式。

# flask实例化
app = Flask(__name__)
api = Api(app)

# 千问大模型调用
def qwen_call(prompt):
  # 输入api_key
  dashscope.api_key = "sk-ee7b83a4dc734804b370c00a69df9ae4"
  # 选择模型种类并传入需整理总结的提示词
  rsp = Generation.call(model='qwen-turbo', prompt=prompt)
  # print(rsp.output.text)
  return rsp.output.text

# 输出格式规范化
def api_output(data=None, code=0, msg='ok') -> dict:
  if data is None:
    data = {}
  return {'err_code': code, 'err_msg': msg, 'data': data}

# 接口返回错误信息
def api_output_err(code=10000, msg='操作失败', data=None) -> dict:
  return api_output(data=data, code=code, msg=msg)

# 内部函数返回处理数据
def handler_return(status=True, result=None, msg='ok') -> dict:
  if result is None:
    result = {}
  return {'status': status, 'msg': msg, 'result': result}

# 内部函数返回异常信息
def handler_return_err(msg='操作失败', status=False) -> dict:
  return handler_return(status=status, msg=msg)

# 博查全网搜索接口
def bocha_web_search(query_list: list) -> dict:
    # 通过api_url选择调用的模型种类
    api_url = "https://api.bochaai.com/v1/web-search"
    # 返回数据队列
    source_list = []
    summary_list = []
    pages_summary = ''
    # 根据问题列表调用博查
    for query_item in query_list:
      # 设置请求格式
      payload = json.dumps({
        'query': query_item.get('query'),
        'count': query_item.get('count'),
        'freshness': query_item.get('freshness'),
        'summary': True
      })
      headers = {
        'Authorization': 'Bearer sk-ac04a679e13f463e9a42f2e68cc44d66',# 博查key
        'Content-Type': 'application/json'
      }
      # 调用博查搜索
      response = requests.request('POST', api_url, headers=headers, data=payload)
      # 获取响应数据
      result = response.json()
      if result.get('code') != 200:
        continue
      # 清洗获得的数据条目
      data = result.get('data')
      # original_query = data.get('queryContext').get('originalQuery')
      web_pages = data.get('webPages').get('value')
      tmp_all_summary = ''
      for web_page in web_pages:
        # 处理网页最后爬取时间
        date_last_crawled = web_page.get('dateLastCrawled')
        if date_last_crawled:
            date_obj = datetime.datetime.fromisoformat(date_last_crawled.replace('Z', ''))
            formatted_date = date_obj.strftime('%Y-%m-%d %H:%M:%S')

        summary_list.append({
          'url': web_page.get('url'),
          'summary': web_page.get('summary'),
        })

        tmp_all_summary += web_page.get('summary')
        page_name = web_page.get('name')
        if len(page_name) > 1:
          source_list.append({
            'title': web_page.get('name'),
            'url': web_page.get('url'),
            'type': 'web',
            'datetime': formatted_date
          })
      pages_summary += tmp_all_summary

    return {'pages_summary': pages_summary, 'summary_list': summary_list, 'source_list': source_list}


# 实际应用举例

class Mediaprod(Resource):
    # 设置响应格式
    return_fields = {
        # 异常处理
        'err_code': fields.Integer,
        'err_msg': fields.String,
        # 设置返回数据格式
        'data': fields.Nested({
            'results': fields.List(fields.Nested({
                'name': fields.String,
                'time': fields.String,
                'desc': fields.String
            })),
            # 设置参考文献格式
            'source_list': fields.List(fields.Nested({
                'title': fields.String,
                'url': fields.String,
                'type': fields.String,
                'datetime': fields.String
            }))
        })
    }
    # flask框架装饰器（用于指定好一些字段做标准化用于返回）
    @marshal_with(return_fields)
    def post(self):
        # 请求参数解析（flask框架提供）获取关键字“query”
        parser = reqparse.RequestParser()
        parser.add_argument('query', type=str, required=True, help='查询参数缺失', location='json')
        args = parser.parse_args()
        query = args.get('query', '')
        # query为空异常处理
        if query.strip() == '':
            return api_output_err(msg='query参数不能为空')

        # 博查提示词设置
        query_list = [
            {
                'query': f"有关{query}的新型技术有哪些",
                'count': 20,
                'freshness': 'fourYear'
            },
            {
                'query': f"有关{query}的应用场景和讨论热点有哪些",
                'count': 20,
                'freshness': 'fourYear'
            },
            {
                'query': f"生产{query}的公司最近的投资和融资情况有哪些",
                'count': 10,
                'freshness': 'fourYear'
            }
        ]
        # 使用博查web搜索进行全网搜索
        search_result = bocha_web_search(query_list)
        # 获取用于千问大模型整理的数据条目
        context = search_result.get('pages_summary')
        context1 = search_result.get('source_list')
        # 千问大模型提示词
        prompt = f'''请基于```中的内容，列出有关{query}的最新媒体动态。"
            ```
            {context}
            {context1}
            ```
            需要将每条信息整理成名称、日期，简介3个部分，结果以json格式展示。
            信息条数最少8条且不超过15条。
            其中名称使用name字段，日期使用time字段，简介使用desc字段。
            重复的信息舍弃。
            名称应为对条目的简略描述。
            简介应包含部分技术的名称和前景，不低于20字。
            如果日期不明确，可以使用对应的信息获取时间作为内容，若日期距今超过五年则舍弃整条信息。
            包含招投标信息或采购信息的条目舍弃。
            '''
        # 调用千问大模型整理
        model_result = qwen_call(prompt)
        # 返回内容清洗
        model_result_list = model_result.split('```')
        model_result_json = model_result_list[1].lstrip('json')
        data = json.loads(model_result_json)
        # 按时间排序
        model_result_json = sorted(data, key=lambda x: x["time"],reverse = True )
        return api_output(
            data={'results': model_result_json, 'source_list': search_result.get('source_list', None)})

# flask设置路由
api.add_resource(Mediaprod, '/Mediaprod')

# flask应用启动和端口设置
if __name__ == '__main__':
    app.run(host='0.0.0.0')