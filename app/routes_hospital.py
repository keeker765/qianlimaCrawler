import ast
import logging
import time
import traceback
from functools import wraps
import pandas as pd
import requests
from flask import request, jsonify, Flask, Blueprint
from logging.handlers import RotatingFileHandler
from openai import OpenAI, api_key
from qianfan import Qianfan
from app import db  # Import SQLAlchemy instance 'db' from app/__init__.py
from app.models import HospitalBid2  # Import the HospitalBid model

bp = Blueprint('main', __name__)
cut_position = 50000
prompts = [
    """
   你是一个关于医院招标产品的预测判断专家, 负责从某一家医院招标信息中找到未来一年内最有可能招标的产品.
你将从我给的医院往年招标信息中找到未来一年内最有可能招标的产品, 不止一个.
1.我给的招标信息包括:
该家医院的每一条招标信息(python dict形式),一条招标信息代表一次招标, 'columns'键为列名值为列名, 'data'键的值为二维列表.
2.每条招标信息包括:
招标标题列(), 招标产品列(如果没有, 就从招标标题中提取), 招标金额列(万), 招标阶段列(反应招标处在哪个阶段), 招标时间列(年月日)
3.pd是某种具体的产品(一定要具体), type是该产品的类别(一定要简洁 概括),并且将这些产品按照未来一年招标概率从高到低排序, 最前面的是最有可能的产品.
4.根据pd的产品名称的具体具体程度排序, 将具体的产品注重程度排在前面, 例如全自动生化分析仪排在医疗设备前面,
5.输出一段话，包括3部分：{中标产品情况显示， 中标金额分布来看， 总结}， 并且按照中标产品情况， 中标金额分布， 总体来看的顺序输出。
6.中标产品情况和中标金额以输出行业统计报告分析姓形式输出， 总结输出该家医院的整体招标情况和比较有可能的未来招标产品的情况.
7.请你输出一段话，不要有分段和标题, 不要有无关信息.不要有换行符号，不要输出markdown形式，不要有*号
8.不要假设，你是一个专业的专家，你知道所有的信息.
    """,
    """
   你是一个关于医院招标产品的预测判断专家, 负责从某一家医院招标信息中找到未来一年内最有可能招标进院的产品.
你将从我给的医院往年招标信息中找到未来一年内最有可能招标的进院产品, 不止一个.
1.我给的招标信息包括:
该家医院的每一条招标信息(python dict形式),一条招标信息代表一次招标, 'columns'键为列名值为列名, 'data'键的值为二维列表.
2.每条招标信息包括:
招标标题列(), 招标产品列(如果没有, 就从招标标题中提取), 招标金额列(万), 招标阶段列(反应招标处在哪个阶段), 招标时间列(年月日)
3.pd是某种具体的进院产品(一定要具体), type是该产品的类别(一定要简洁 概括),并且将这些产品按照未来一年招标概率从高到低排序, 最前面的是最有可能的进院产品.
4.根据pd的产品名称的具体具体程度排序, 将具体的产品注重程度排在前面, 例如全自动生化分析仪排在医疗设备前面,
5.产品必须是实体的可进院的, 也就是你得先筛选一遍.
6.输出一段话，包括3部分：{进院产品情况， 进院产品金额分布， 总结}， 并且按照中标进院产品情况， 进院产品金额分布， 总体来看的顺序输出。
7.进院产品情况和进院产品情况以输出行业统计报告分析输出， 总结输出该家医院的整体招标情况和比较有可能的未来招标进院产品的情况.
8.请你输出一段话，不要有分段和标题, 不要有无关信息，不要有类似'根据提供的招标信息'这样的输出, 不要有换行符号，不要输出markdown形式，不要有*号
9.不要假设，你是一个专业的专家，你知道所有的信息.
    """,
    """
   你是一个关于医院招标产品的预测判断专家, 负责从某一家医院招标信息中找到未来一年内最有可能招标进行设备更新更换的产品
你将从我给的医院往年招标信息中找到未来一年内为了更新或者替换设备最有可能招标的设备, 不止一个.
1.我给的招标信息包括:
该家医院的每一条招标信息(python dict形式),一条招标信息代表一次招标, 'columns'键为列名值为列名, 'data'键的值为二维列表.
2.每条招标信息包括:
招标标题列(), 招标产品列(如果没有, 就从招标标题中提取), 招标金额列(万), 招标阶段列(反应招标处在哪个阶段), 招标时间列(年月日)\n
3.按照设备更新周期为5年为周期---5年之前左右采购的产品，并且5年之内没有采购的产品
4.pd是某种具体的设备产品(一定要具体), type是该产品的类别(一定要简洁 概括),并且将这些设备产品按照未来一年招标概率从高到低排序, 最前面的是最有可能的设备产品.\n
5.产品必须是实体的设备, 也就是你得先筛选一遍.
6.输出一段话，包括3部分：{设备产品情况， 中标设备金额分布， 总结}， 并且按照设备产品情况， 中标设备金额分布， 总体来看的顺序输出,严格按照格式输出。
7.中标设备产品情况和中标设备金额以行业输出统计报告分析（先计算数据）输出， 总结输出该家医院的整体设备招标情况和比较有可能的未来招标产品设备的情况.
8.请你输出一段话，不要有分段和标题, 不要有无关信息!!!.不要有换行符号，不要输出markdown形式，不要有*号
9.不要假设，你是一个专业的专家，你知道所有的信息.
    """
]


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


setup_logging()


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


def _apply2list(result: str) -> list[str]:
    apply = None
    original_result = result
    try:
        result = result.replace('python', '')
        result = result.replace('[str]', '')
        result = result[result.find('['):]
        result = result[:result.rfind(']') + 1]
        apply = ast.literal_eval(result)
    except Exception as e:
        logging.error(f'出错原因{e}')
        logging.error(original_result)
        raise
    finally:
        if type(apply) != list:
            return False
        else:
            return apply


def creat_model(client_, model_name, prompt_, message_):
    session = {"conversation": [
        {
            "role": "system",
            "content": "",
        },
        {
            "role": "user",
            "content": "",
        },
    ], }
    session['conversation'][0]['content'] = prompt_
    session['conversation'][1]['content'] = message_
    com = client_.chat.completions.create(
        model=model_name,
        temperature=0.3,
        messages=session['conversation'],
        stream=False,
    )
    return com.choices[0].message.content


qianfan_client = Qianfan(access_key="ALTAKsXDIENEfae8xZn4K5lptI",
                         secret_key="81c31338ea344450bbced3bd07867fe4", )
deepseek_client = OpenAI(api_key="sk-f054a43c51ef459f831e9c3aef6c0867",
                         base_url="https://api.deepseek.com", )
tongyi_client = OpenAI(api_key='sk-0d79a4814d6c43c1868b13813442647f',
                       base_url="https://dashscope.aliyuncs.com/compatible-mode/v1", )

app = Flask(__name__)


@bp.route('/currentProductions', methods=['GET'])
@log_request
def get_current_productions():
    hospital_name = request.args.get('hospital_name')
    if not hospital_name:
        return jsonify({"err_code": 400, "err_msg": "hospital_name parameter is missing"}), 400

    productions = HospitalBid2.query.with_entities(
        HospitalBid2.production_1, HospitalBid2.amount, HospitalBid2.supplier
    ).filter(
        HospitalBid2.hospital_name == hospital_name,
        HospitalBid2.production_1 != '',
        HospitalBid2.stage == '结果',
        ~HospitalBid2.production_1.like('%医疗设备%'),
        ~HospitalBid2.production_1.like('%未明确%'),
        HospitalBid2.supplier != '',
        HospitalBid2.amount != 0.0,
        ~HospitalBid2.project.like('%流标%')
    ).order_by(
        HospitalBid2.year.desc(),
        HospitalBid2.month.desc(),
        HospitalBid2.day.desc()
    ).limit(10).all()

    data = [{"production_1": p.production_1, "amount": str(p.amount), "supplier": p.supplier} for p in
            productions]  # Convert Decimal to string for jsonify
    return jsonify({"err_code": 0, "err_msg": "ok", "hospital_name": hospital_name, "data": data})


@bp.route('/newProducts', methods=['GET'])
@log_request
def get_new_products():
    hospital_name = request.args.get('hospital_name')
    pd_type = request.args.get('pd_type')
    if not hospital_name or not pd_type:
        return jsonify({"err_code": 400, "err_msg": "hospital_name or pd_type parameter is missing"}), 400

    productions = HospitalBid2.query.with_entities(
        HospitalBid2.production_1, HospitalBid2.amount, HospitalBid2.type
    ).filter(
        HospitalBid2.hospital_name == hospital_name,
        HospitalBid2.type == pd_type,
        HospitalBid2.stage == '结果',
        HospitalBid2.production_1 != '',
        HospitalBid2.production_1 != '/',
        ~HospitalBid2.production_1.like('%医疗设备%'),
        ~HospitalBid2.production_1.like('%未明确%'),
        HospitalBid2.amount != 0.0
    ).order_by(
        HospitalBid2.year.desc(),
        HospitalBid2.month.desc(),
        HospitalBid2.day.desc()
    ).limit(10).all()

    data = [{"production_1": p.production_1, "amount": str(p.amount), "type": p.type} for p in
            productions]  # Convert Decimal to string for jsonify
    return jsonify({"err_code": 0, "err_msg": "ok", "hospital_name": hospital_name, "data": data})


@bp.route('/popularProducts', methods=['GET'])
@log_request
def get_popular_products():
    hospital_name = request.args.get('hospital_name')
    pd_type = request.args.get('pd_type')
    if not hospital_name or not pd_type:
        return jsonify({"err_code": 400, "err_msg": "hospital_name or pd_type parameter is missing"}), 400

    productions = db.session.query(
        HospitalBid2.production_1, HospitalBid2.amount, HospitalBid2.type, db.func.count().label('count')
    ).filter(
        HospitalBid2.hospital_name == hospital_name,
        HospitalBid2.type == pd_type,
        HospitalBid2.stage == '结果',
        HospitalBid2.production_1 != '',
        HospitalBid2.production_1 != '/',
        ~HospitalBid2.production_1.like('%医疗设备%'),
        ~HospitalBid2.production_1.like('%未明确%'),
        HospitalBid2.amount != 0.0,
        HospitalBid2.stage == '结果'
    ).group_by(HospitalBid2.production_1).order_by(
        db.desc('count'),
        HospitalBid2.year.desc(),
        HospitalBid2.month.desc(),
        HospitalBid2.day.desc()
    ).limit(10).all()

    data = [{"production_1": p.production_1, "amount": str(p.amount), "type": p.type} for p in
            productions]  # Convert Decimal to string for jsonify
    return jsonify({"err_code": 0, "err_msg": "ok", "hospital_name": hospital_name, "data": data})


@bp.route('/strongDistributors', methods=['GET'])
@log_request
def get_strong_distributors():
    hospital_name = request.args.get('hospital_name')
    pd_type = request.args.get('pd_type')
    if not hospital_name or not pd_type:
        return jsonify({"err_code": 400, "err_msg": "hospital_name or pd_type parameter is missing"}), 400

    distributors = db.session.query(
        HospitalBid2.supplier, HospitalBid2.amount, HospitalBid2.production_1, HospitalBid2.type,
        db.func.count().label('count')
    ).filter(
        HospitalBid2.hospital_name == hospital_name,
        HospitalBid2.type == pd_type,
        HospitalBid2.production_1 != '',
        HospitalBid2.production_1 != '/',
        ~HospitalBid2.production_1.like('%医疗设备%'),
        ~HospitalBid2.production_1.like('%未明确%'),
        HospitalBid2.supplier != '',
        HospitalBid2.amount != 0.0,
        HospitalBid2.stage == '结果',
        ~HospitalBid2.project.like('%流标%'),
        HospitalBid2.supplier != hospital_name  # Exclude hospital_name from supplier
    ).group_by(HospitalBid2.supplier).order_by(
        db.desc('count'),
        HospitalBid2.year.desc(),
        HospitalBid2.month.desc(),
        HospitalBid2.day.desc()
    ).limit(10).all()

    data = [{"supplier": d.supplier, "amount": str(d.amount), "production_1": d.production_1, "type": d.type} for d in
            distributors]  # Convert Decimal to string for jsonify
    return jsonify({"err_code": 0, "err_msg": "ok", "hospital_name": hospital_name, "data": data})


@bp.route('/newDistributors', methods=['GET'])
@log_request
def get_new_distributors():
    hospital_name = request.args.get('hospital_name')
    pd_type = request.args.get('pd_type')
    if not hospital_name or not pd_type:
        return jsonify({"err_code": 400, "err_msg": "hospital_name or pd_type parameter is missing"}), 400

    distributors = db.session.query(
        HospitalBid2.supplier, HospitalBid2.amount, HospitalBid2.production_1, HospitalBid2.type,
        db.func.count().label('count'), HospitalBid2.year, HospitalBid2.month, HospitalBid2.day
    ).filter(
        HospitalBid2.hospital_name == hospital_name,
        HospitalBid2.type == pd_type,
        HospitalBid2.supplier != '',
        HospitalBid2.supplier != hospital_name,  # Exclude hospital_name from supplier
        HospitalBid2.production_1 != '',
        HospitalBid2.production_1 != '/',
        ~HospitalBid2.production_1.like('%医疗设备%'),
        ~HospitalBid2.production_1.like('%未明确%'),
        HospitalBid2.stage == '结果',
        HospitalBid2.amount != 0.0,
        ~HospitalBid2.project.like('%流标%')
    ).group_by(HospitalBid2.supplier).order_by(
        HospitalBid2.year,
        HospitalBid2.month,
        HospitalBid2.day.desc()
    ).limit(10).all()

    data = [{"supplier": d.supplier, "amount": str(d.amount), "production_1": d.production_1, "type": d.type} for d in
            distributors]  # Convert Decimal to string for jsonify
    return jsonify({"err_code": 0, "err_msg": "ok", "hospital_name": hospital_name, "data": data})


@bp.route('/powerfulDistributors', methods=['GET'])
@log_request
def get_powerful_distributors():
    hospital_name = request.args.get('hospital_name')
    pd_type = request.args.get('pd_type')
    if not hospital_name or not pd_type:
        return jsonify({"err_code": 400, "err_msg": "hospital_name or pd_type parameter is missing"}), 400

    prompt = '''
        你是一个关于医院的专业的公司招标能力判断专家, 负责从某一家医院招标信息中找到最有能力的招标公司.
        你将从我给的招标信息中找到最有能力的公司.
        我给的招标信息包括:
        1.该家医院的每一条招标信息(python dict形式),一条招标信息代表一次招标, 'columns'键为列名值为5个列名, 'data'键的值为二维列表.
        每条招标信息包括:
        招标标题列, 招标公司列, 招标金额列(万), 招标产品列(如果没有, 就从招标标题中提取), 招标阶段列.
        2.该家医院招标次数前20家公司的招标数量, 用python dict形式表示, 'columns'键为列名值为公司名字, 'data'键的值为招标数量.
        3.该家医院招标金额前20家公司的招标总金额, 用python dict形式表示, 'columns'键为列名值为公司名字, 'data'键的值为招标总金额.
        4.按照招标总金额最高为第一性原则, 从招标数量, 招标金额, 招标产品, 招标阶段, 招标公司这五个维度进行排序, 找到最好的公司.
        5.最多输出5家公司名称, 不要添加任何无关信息
        6.请你严格按照python的list来输出 ， 例如输出['厦门福莱恩电子科技有限公司', '中国电信有限公司'], 不要添加任何无关信息
        '''

    query_SQL = """
        SELECT supplier, project, amount, production_1, stage
        FROM `Bid and Tender Details Table2`
        WHERE stage != ''
          AND supplier !=''
          AND hospital_name = :hospital_name 
          AND `type` = :pd_type;           
            """  # NOTE: This SQL query is still using raw SQL, consider converting to SQLAlchemy ORM for better consistency

    def get_projects(hospital_name, pd_type):
        """获取招标信息."""
        print('获取关于招标商招标信息中')
        project_query = db.session.execute(db.text(query_SQL),
                                           {"hospital_name": hospital_name, "pd_type": pd_type}).fetchall()

        if not project_query:
            raise Exception('数据库未找到医院名')

        df = pd.DataFrame(project_query)
        df.to_csv('project_query.csv')
        df['amount'] = df['amount'].astype(float)

        # 招标数量分公司
        df_count = df.groupby('supplier').size().reset_index(name='count').sort_values(by='count', ascending=False)[
                   :20].reset_index(drop=True)
        df_count_to_dict = df_count.to_dict(index=False, orient='tight')

        df_amount_sum = df.groupby('supplier')['amount'].sum().apply(
            lambda x: float(f'{x:.2f}') if x != '' and x is not None else x).reset_index(
            name='amount_sum').sort_values(by='amount_sum', ascending=False)[:20].reset_index(drop=True)
        df_amount_sum_to_dict = df_amount_sum.to_dict(index=False, orient='tight')

        df_dic = df.to_dict(index=False, orient='tight')
        print('成功获取招标商招标信息')

        return df_dic, df_count_to_dict, df_amount_sum_to_dict

    try:
        projects, count_company, amount_sum_company = get_projects(hospital_name, pd_type)
        text = '公司招标金额总数:' + str(amount_sum_company) + '\n公司招标数量:' + str(
            count_company) + '\n招标信息:' + str(projects)
        text = text[:cut_position]

        for i in range(max_retry := 5):
            apply = creat_model(tongyi_client, 'qwen-plus', prompt, text)
            apply = _apply2list(apply)
            if apply:
                break
            else:
                print('模型输出错误, 重新生成')
        if i == max_retry:
            raise Exception('模型输出错误')
    except Exception as e:
        return jsonify({"err_code": 10000,
                        "err_msg": str(e),
                        "hospital_name": hospital_name,
                        "data": []})
    else:
        return jsonify({"err_code": 0,
                        "err_msg": "ok",
                        "hospital_name": hospital_name,
                        "data": apply})


@bp.route('/productionDemandAnalysis', methods=['GET'])
@log_request
def production_demand_analysis():
    hospital_name = request.args.get('hospital_name')
    if not hospital_name:
        return jsonify({"err_code": 400, "err_msg": "hospital_name parameter is missing"}), 400

    prompt = prompts[0]
    query_SQL = """
        SELECT project, production_1,supplier, amount, stage, datetime
        FROM (
            SELECT project, production_1, amount, stage, supplier,
                   STR_TO_DATE(
                       CONCAT(
                           CAST(SUBSTRING(`year`, 1, 4) AS UNSIGNED), '-',
                           CAST(SUBSTRING(`month`, 1, 2) AS UNSIGNED), '-',
                           CAST(SUBSTRING(`day`, 1, 2) AS UNSIGNED)
                       ), '%%Y-%%m-%%d'
                   ) AS datetime
            FROM `Bid and Tender Details Table2`
            WHERE stage != ''
                  AND hospital_name = :hospital_name1
                  AND amount != 0.0
        ) sub
        WHERE datetime >= (
            SELECT DATE_SUB(MAX(datetime), INTERVAL 2 YEAR)
            FROM (
                SELECT STR_TO_DATE(
                           CONCAT(
                               CAST(SUBSTRING(`year`, 1, 4) AS UNSIGNED), '-',
                               CAST(SUBSTRING(`month`, 1, 2) AS UNSIGNED), '-',
                               CAST(SUBSTRING(`day`, 1, 2) AS UNSIGNED)
                           ), '%%Y-%%m-%%d'
                       ) AS datetime
                FROM `Bid and Tender Details Table2`
                WHERE stage != ''
                      AND hospital_name = :hospital_name2
                      AND amount != 0.0
            ) sub2
        )
        ORDER BY datetime DESC;
    """  # NOTE: This SQL query is still using raw SQL, consider converting to SQLAlchemy ORM for better consistency

    def _get_projects(hospital_name):
        """获取招标信息."""
        print('获取关于招标商招标信息中')
        project_query = db.session.execute(db.text(query_SQL), {"hospital_name1": hospital_name,
                                                                "hospital_name2": hospital_name}).fetchall()

        if not project_query:
            response = requests.post('http://47.104.174.42:6020/Recentbid', json={'query': hospital_name})
            data = response.json().get('data')['source_list']
            return str(data)
        else:
            df = pd.DataFrame(project_query)
            df.to_csv('project_query.csv')
            df['amount'] = df['amount'].astype(float)
            df_dic = df.to_dict(index=False, orient='tight')
            print('成功获取招标商招标信息')
            return df_dic

    try:
        projects = _get_projects(hospital_name)
        if projects:
            text = 'HOSPITAL_TENDER_INFO=' + str(projects)
            text = text[:cut_position]
        else:
            raise
        apply_data = creat_model(tongyi_client, 'qwen-plus', prompt, text).strip()
        print(apply_data)
        return jsonify({"err_code": 0, "err_msg": "ok", "hospital_name": hospital_name, "data": apply_data})

    except Exception as e:
        traceback_info = traceback.format_exc()
        print(traceback_info)
        return jsonify({"err_code": 10000,
                        "err_msg": str(e),
                        "hospital_name": hospital_name,
                        "data": ""})


@bp.route('/productionAdmissionAnalysis', methods=['GET'])
@log_request
def production_admission_analysis():
    hospital_name = request.args.get('hospital_name')
    if not hospital_name:
        return jsonify({"err_code": 400, "err_msg": "hospital_name parameter is missing"}), 400

    prompt = prompts[1]
    query_SQL = """
        SELECT project, production_1, amount, stage,
            STR_TO_DATE(CONCAT(`year`, '-', `month`, '-', `day`), '%%Y-%%m-%%d') AS datetime
        FROM `Bid and Tender Details Table2`
        WHERE stage != ''
            AND hospital_name = :hospital_name
            AND amount != 0.0
        ORDER BY `year` DESC, `month` DESC, `day` DESC;
    """  # NOTE: This SQL query is still using raw SQL, consider converting to SQLAlchemy ORM for better consistency

    def _get_projects(hospital_name):
        """获取招标信息."""
        print('获取关于招标商招标信息中')
        project_query = db.session.execute(db.text(query_SQL), {"hospital_name": hospital_name}).fetchall()

        if not project_query:
            response = requests.post('http://47.104.174.42:6020/Recentbid', json={'query': hospital_name})
            data = response.json().get('data')['source_list']
            return str(data)
        else:
            df = pd.DataFrame(project_query)
            df.to_csv('project_query.csv')
            df['amount'] = df['amount'].astype(float)
            df_dic = df.to_dict(index=False, orient='tight')
            print('成功获取招标商招标信息')
            return df_dic

    try:
        projects = _get_projects(hospital_name)
        if projects:
            text = 'HOSPITAL_TENDER_INFO=' + str(projects)
            text = text[:cut_position]
        else:
            raise
        apply_data = creat_model(tongyi_client, 'qwen-plus', prompt, text).strip()
        print(apply_data)
        return jsonify({"err_code": 0, "err_msg": "ok", "hospital_name": hospital_name, "data": apply_data})

    except Exception as e:
        traceback_info = traceback.format_exc()
        print(traceback_info)
        return jsonify({"err_code": 10000,
                        "err_msg": str(e),
                        "hospital_name": hospital_name,
                        "data": ""})


@bp.route('/equipmentReplacementAnalysis', methods=['GET'])
@log_request
def equipment_replacement_analysis():
    hospital_name = request.args.get('hospital_name')
    if not hospital_name:
        return jsonify({"err_code": 400, "err_msg": "hospital_name parameter is missing"}), 400

    prompt = prompts[2]
    query_SQL = """
        SELECT project, production_1, amount, stage,
            STR_TO_DATE(CONCAT(`year`, '-', `month`, '-', `day`), '%%Y-%%m-%%d') AS datetime
        FROM `Bid and Tender Details Table2`
        WHERE stage != ''
            AND hospital_name = :hospital_name
            AND amount != 0.0
        ORDER BY `year` DESC, `month` DESC, `day` DESC;
    """  # NOTE: This SQL query is still using raw SQL, consider converting to SQLAlchemy ORM for better consistency

    def _get_projects(hospital_name):
        """获取招标信息."""
        print('获取关于招标商招标信息中')
        project_query = db.session.execute(db.text(query_SQL), {"hospital_name": hospital_name}).fetchall()

        if not project_query:
            response = requests.post('http://47.104.174.42:6020/Recentbid', json={'query': hospital_name})
            data = response.json().get('data')['source_list']
            return str(data)
        else:
            df = pd.DataFrame(project_query)
            df.to_csv('project_query.csv')
            df['amount'] = df['amount'].astype(float)
            df_dic = df.to_dict(index=False, orient='tight')
            print('成功获取招标商招标信息')
            return df_dic

    try:
        projects = _get_projects(hospital_name)
        if projects:
            text = 'HOSPITAL_TENDER_INFO=' + str(projects)
            text = text[:cut_position]
        else:
            raise
        apply_data = creat_model(tongyi_client, 'qwen-plus', prompt, text).strip()
        print(apply_data)
        return jsonify({"err_code": 0, "err_msg": "ok", "hospital_name": hospital_name, "data": apply_data})

    except Exception as e:
        traceback_info = traceback.format_exc()
        print(traceback_info)
        return jsonify({"err_code": 10000,
                        "err_msg": str(e),
                        "hospital_name": hospital_name,
                        "data": ""})
