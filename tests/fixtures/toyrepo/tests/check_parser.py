from pkg.parser import parse_http_response


def check_parse_http_response():
    assert parse_http_response("HTTP/1.1 200 OK")
