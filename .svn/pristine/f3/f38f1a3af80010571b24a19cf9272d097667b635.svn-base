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

    def __init__(self, host, port):
        super().__init__()
        self.host = host
        self.port = int(port)
        self.running = False
        self.flag = False
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.lock = threading.Lock()

    def start(self):
        self.running = True
        super().start()

    def run(self):
        try:
            self.socket.connect((self.host, self.port))
            print("Connected to server")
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
        except ConnectionRefusedError:
            print("服务端连接失败，请检查网络连接或服务端是否启动")  # 警告信号
        except Exception as e:
            print("服务端连接异常，请检查网络连接或服务端是否启动")  # 警告信号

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