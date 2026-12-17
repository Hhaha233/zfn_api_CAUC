import json
import unittest
from unittest.mock import MagicMock, patch

import requests

import zfn_api
from zfn_api import Client


BASE_URL = "http://jwgl.example.edu.cn/"

PERMISSION_HTML = (
    "<html><head><title>错误提示</title></head>"
    "<body><p class=\"error_title\">无功能权限</p></body></html>"
)
ERROR_HTML = (
    "<html><head><title>错误提示</title></head>"
    "<body><p class=\"error_title\">系统维护中</p></body></html>"
)
LOGIN_HTML = "<html><body><h5>用户登录</h5></body></html>"
LEGACY_INFO_HTML = (
    "<html><body>"
    "<div class=\"col-sm-6\"><div class=\"form-group\">"
    "<label class=\"col-sm-4 control-label\">学号：</label>"
    "<div class=\"col-sm-8\"><p class=\"form-control-static\">123</p></div>"
    "</div></div>"
    "<div class=\"col-sm-6\"><div class=\"form-group\">"
    "<label class=\"col-sm-4 control-label\">姓名：</label>"
    "<div class=\"col-sm-8\"><p class=\"form-control-static\">张三</p></div>"
    "</div></div>"
    "<div class=\"col-sm-4\"><div class=\"form-group\">"
    "<label class=\"col-sm-4 control-label\">学院名称：</label>"
    "<div class=\"col-sm-8\"><p class=\"form-control-static\">计算机学院</p></div>"
    "</div></div>"
    "<div class=\"col-sm-4\"><div class=\"form-group\">"
    "<label class=\"col-sm-4 control-label\">专业名称：</label>"
    "<div class=\"col-sm-8\"><p class=\"form-control-static\">软件工程</p></div>"
    "</div></div>"
    "<div class=\"col-sm-4\"><div class=\"form-group\">"
    "<label class=\"col-sm-4 control-label\">班级名称：</label>"
    "<div class=\"col-sm-8\"><p class=\"form-control-static\">1班</p></div>"
    "</div></div>"
    "</body></html>"
)


def make_response(body, status=200, content_type="text/html;charset=UTF-8"):
    if not isinstance(body, (str, bytes)):
        body = json.dumps(body, ensure_ascii=False)
    if isinstance(body, str):
        body = body.encode("utf-8")
    resp = requests.Response()
    resp.status_code = status
    resp._content = body
    resp.headers["Content-Type"] = content_type
    resp.encoding = "utf-8"
    return resp


def json_response(data, status=200):
    return make_response(data, status, "application/json;charset=UTF-8")


def make_client():
    return Client(cookies={}, base_url=BASE_URL, timeout=1)


class ResponseErrorMappingTests(unittest.TestCase):
    def setUp(self):
        self.client = make_client()
        self.client.sess = MagicMock()
        self.traceback_patch = patch.object(zfn_api.traceback, "print_exc")
        self.traceback_patch.start()

    def tearDown(self):
        self.traceback_patch.stop()

    def get_grade_with(self, response=None, error=None):
        if error is not None:
            self.client.sess.post.side_effect = error
        else:
            self.client.sess.post.return_value = response
        return self.client.get_grade(2026, 1)

    def test_non_200_response_returns_2333(self):
        result = self.get_grade_with(make_response("error", 500))
        self.assertEqual(result["code"], 2333)

    def test_permission_html_returns_2334(self):
        result = self.get_grade_with(make_response(PERMISSION_HTML))
        self.assertEqual(result["code"], 2334)

    def test_other_html_error_page_returns_2335(self):
        result = self.get_grade_with(make_response(ERROR_HTML))
        self.assertEqual(result["code"], 2335)

    def test_login_html_returns_1006(self):
        result = self.get_grade_with(make_response(LOGIN_HTML))
        self.assertEqual(result["code"], 1006)

    def test_non_json_response_returns_2335(self):
        result = self.get_grade_with(make_response("not-json", content_type="text/plain"))
        self.assertEqual(result["code"], 2335)

    def test_timeout_returns_1003(self):
        result = self.get_grade_with(error=requests.exceptions.Timeout())
        self.assertEqual(result["code"], 1003)
        self.assertEqual(result["msg"], "获取成绩超时")

    def test_network_error_returns_2337(self):
        result = self.get_grade_with(error=requests.exceptions.ConnectionError())
        self.assertEqual(result["code"], 2337)

    def test_malformed_data_returns_2336(self):
        result = self.get_grade_with(json_response({"items": [{"xm": "缺少学号"}]}))
        self.assertEqual(result["code"], 2336)

    def test_unknown_error_returns_5200(self):
        result = self.get_grade_with(error=RuntimeError("boom"))
        self.assertEqual(result["code"], 5200)
        self.assertIn("boom", result["msg"])

    def test_successful_grade(self):
        response = json_response(
            {
                "items": [
                    {
                        "xh": "123",
                        "xm": "张三",
                        "kch_id": "C001",
                        "kcmc": "高等数学",
                        "jsxm": "李老师",
                        "jxbmc": "数学1班",
                        "xf": "4",
                        "cj": "95",
                        "jd": "4.0",
                    }
                ]
            }
        )
        result = self.get_grade_with(response)
        self.assertEqual(result["code"], 1000)
        self.assertEqual(result["data"]["sid"], "123")
        self.assertEqual(result["data"]["count"], 1)
        self.assertEqual(result["data"]["courses"][0]["title"], "高等数学")


class GetInfoTests(unittest.TestCase):
    def setUp(self):
        self.client = make_client()
        self.client.sess = MagicMock()
        self.requested = []
        self.traceback_patch = patch.object(zfn_api.traceback, "print_exc")
        self.traceback_patch.start()

    def tearDown(self):
        self.traceback_patch.stop()

    def install_get(self, handler):
        def fake_get(url, **kwargs):
            self.requested.append((url, kwargs.get("params")))
            return handler(url, kwargs)

        self.client.sess.get.side_effect = fake_get

    def test_get_info_uses_n100808_by_default(self):
        info = {
            "xh": "123",
            "xm": "张三",
            "zsjg_id": "计算机学院",
            "zyh_id": "软件工程",
            "bh_id": "软件1班",
            "xjztdm": "在读",
            "ksh": "456",
        }
        self.install_get(lambda url, kwargs: json_response(info))
        result = self.client.get_info()
        self.assertEqual(result["code"], 1000)
        self.assertEqual(result["data"]["sid"], "123")
        self.assertEqual(result["data"]["college_name"], "计算机学院")
        self.assertEqual(result["data"]["major_name"], "软件工程")
        self.assertEqual(result["data"]["class_name"], "软件1班")
        self.assertIsNone(result["data"]["phone_number"])
        self.assertEqual(len(self.requested), 1)
        self.assertEqual(self.requested[0][1]["gnmkdm"], "N100808")

    def test_get_info_falls_back_to_n100801(self):
        def handler(url, kwargs):
            if kwargs["params"]["gnmkdm"] == "N100808":
                return make_response(PERMISSION_HTML)
            return json_response({"xh": "123", "xm": "张三"})

        self.install_get(handler)
        result = self.client.get_info()
        self.assertEqual(result["code"], 1000)
        self.assertEqual(
            [item[1]["gnmkdm"] for item in self.requested], ["N100808", "N100801"]
        )

    def test_get_info_falls_back_to_legacy_html(self):
        def handler(url, kwargs):
            if "xsgrxxwh_cxXsgrxx.html" in url:
                return make_response(LEGACY_INFO_HTML)
            return make_response(PERMISSION_HTML)

        self.install_get(handler)
        result = self.client.get_info()
        self.assertEqual(result["code"], 1000)
        self.assertEqual(result["data"]["sid"], "123")
        self.assertEqual(result["data"]["name"], "张三")
        self.assertEqual(result["data"]["college_name"], "计算机学院")
        self.assertEqual(len(self.requested), 3)

    def test_get_info_returns_2334_when_all_endpoints_lack_permission(self):
        self.install_get(lambda url, kwargs: make_response(PERMISSION_HTML))
        result = self.client.get_info()
        self.assertEqual(result["code"], 2334)
        self.assertEqual(len(self.requested), 3)

    def test_get_info_null_json_delegates_to_legacy_parser(self):
        self.install_get(lambda url, kwargs: json_response(None))
        self.client._get_info = MagicMock(return_value={"code": 1000, "msg": "ok", "data": {}})
        result = self.client.get_info()
        self.assertEqual(result["code"], 1000)
        self.client._get_info.assert_called_once_with()
        self.assertEqual(len(self.requested), 1)

    def test_get_info_missing_student_id_returns_2336(self):
        self.install_get(lambda url, kwargs: json_response({"xm": "张三"}))
        result = self.client.get_info()
        self.assertEqual(result["code"], 2336)
        self.assertEqual(len(self.requested), 1)


class LoginTests(unittest.TestCase):
    def test_login_with_kaptcha_restores_route_cookie_and_returns_success(self):
        client = make_client()
        client.sess = MagicMock()
        client.sess.post.return_value = make_response("<html></html>")
        client.sess.cookies.get_dict.return_value = {"JSESSIONID": "new-session"}
        with patch.object(Client, "encrypt_password", return_value="encrypted"):
            result = client.login_with_kaptcha(
                "sid",
                "csrf",
                {"JSESSIONID": "old-session", "route": "route-value"},
                "password",
                "modulus",
                "exponent",
                "kaptcha",
            )
        self.assertEqual(result["code"], 1000)
        self.assertEqual(client.cookies["route"], "route-value")
        self.assertEqual(client.cookies["JSESSIONID"], "new-session")


if __name__ == "__main__":
    unittest.main()