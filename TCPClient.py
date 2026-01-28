import sys
import socket
from PyQt5.QtWidgets import QApplication, QMainWindow, QLabel, QVBoxLayout, QWidget, QPushButton, QLineEdit, QTextEdit
from PyQt5.QtCore import QThread, pyqtSignal, Qt
import threading

from PyQt5.QtCore import QThread, pyqtSignal, QTimer
import socket
import time
import pandas as pd
from queue import Queue

class TCPClient(QThread):
    datasignal = pyqtSignal(str)  # 数据信号
    data_queue = Queue()  # 数据队列

    def __init__(self, host, port, timeout=5):
        super().__init__()
        self.host = host
        self.port = int(port)
        self.running = False
        self.flag = False
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.settimeout(timeout)  # 设置连接超时时间
        self.lock = threading.Lock()
        self.connect_error = None  # 存储连接错误信息

    def start(self):
        self.running = True
        super().start()

    def run(self):
        try:
            self.socket.connect((self.host, self.port))
            print("Connected to server")
            self.socket.settimeout(None)  # 连接成功后取消超时限制
            while self.running:
                self.flag = True
                data = self.socket.recv(1024).decode('ascii')  # Buffer size is 1024 bytes
                # print(f"Received: {data}")
                if not data:
                    print("Connection closed by server")
                    break
                if "\r\n" in data:
                    messages = data.split("\r\n")
                    for message in messages[:-1]:
                        self.data_queue.put(message)
        except socket.timeout:
            self.connect_error = "连接超时：请检查设备是否开机、网线是否连接或IP地址是否正确"
            print(self.connect_error)
        except ConnectionRefusedError:
            self.connect_error = "连接被拒绝：设备端口未开放或服务未启动"
            print(self.connect_error)
        except OSError as e:
            if e.errno == 10065 or "unreachable" in str(e).lower():
                self.connect_error = "网络不可达：请检查设备IP和本机IP是否在同一网段"
            else:
                self.connect_error = f"网络错误：{str(e)}"
            print(self.connect_error)
        except Exception as e:
            self.connect_error = f"连接异常：{str(e)}"
            print(self.connect_error)

    def write(self, data):
        with self.lock:    
            # print(f"write: {data}")
            try:
                while not self.flag:
                    time.sleep(0.1)
                self.socket.sendall((data + "\r\n").encode('ascii'))
            except Exception as e:
                print(f"Error: {str(e)}")

    def read(self, timeout=None):
        if timeout is None:
            timeout = 1000000000  # 无限等待
        start_time = time.time()
        while self.data_queue.empty():
            if time.time() - start_time > timeout:
                return None
        return self.data_queue.get()
        # if timeout is None:
        #     return self.data_queue.get()
        # else:
        #     try:
        #         return self.data_queue.get(timeout=timeout)
        #     except:
        #         return None

    def stop(self):
        self.running = False
        self.flag = False
        self.socket.shutdown(socket.SHUT_RDWR)
        self.socket.close()
        super().terminate()

if __name__ == '__main__':
    def fun(data):
        print("func:",data)

    app = QApplication(sys.argv)
    client = TCPClient("127.0.0.1", 5090, func=fun)
    client.start()
    sys.exit(app.exec_())