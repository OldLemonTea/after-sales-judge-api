import pymysql

def get_conn():
    return pymysql.connect(
        host="127.0.0.1",
        port=3307,
        user="root",
        password="123456",
        database="after_sales",
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor
    )