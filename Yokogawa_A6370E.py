
import os
import datetime
import time
import pandas as pd
from queue import Queue 
import logging
import threading
import json
from datetime import datetime

from PyQt5 import QtWidgets, QtCore, QtGui
from PyQt5.QtGui import QStandardItemModel, QStandardItem, QBrush
from PyQt5.QtWidgets import QMessageBox, QTableView, QHeaderView
from PyQt5.QtCore import Qt
from Ui_ControlTab import Ui_MainWindow
from tool import *
from TCPClient import TCPClient
from TCPServer import TCPServer
from MyPlot import MyPlot

if getattr(sys, 'frozen', False):
    root_path = os.path.dirname(os.path.abspath(sys.executable))
else:
    root_path = os.path.dirname(os.path.abspath(sys.argv[0]))

VERSION = "Unknown" if not os.path.exists("更新内容.csv") or \
    pd.read_csv("更新内容.csv", header=None, index_col=None).iloc[-1, 0] is None \
    else pd.read_csv("更新内容.csv", header=None, index_col=None).iloc[-1, 0]

class Yokogawa_A6370E(QtWidgets.QMainWindow, Ui_MainWindow):
    """
    This is a class for the Yokogawa A6370 Optical Spectrum Analyzer.
    """
    # 表头
    header = {"项目":0, "当前值":1, "平均值":2, "最小值":3, "最大值":4, "采样数":5, "单位":6}
    # 单位
    units = ["dB", "db(/0.1nm)", "dBm", "dBm", "nm", "nm", "nm", "nm", "nm", "nm"]
    # 表格索引
    item = {"SMSR":0, "OSNR":1, "POWER":2, "PK LEVEL":3, "PEAK WL":4, "sigma":5, "Ksigma":6, "20db WIDTH":7, "CTR WL":8, "MODE OFFSET":9}
    # 光谱仪返回数据索引
    dataNames = {"PEAK WL":0, "PK LEVEL":1, "CTR WL":2, "20db WIDTH":3, "SMSR":4 ,"smsr(R)":5 ,"MODE OFFSET":6 ,"mode ofst(R)":7 ,"OSNR":8 ,"POWER":9,"sigma":10,"Ksigma":11}
    # 扫描模式索引
    sweep_mode = {"SINGLE": 1, "REPEAT": 2, "AUTO": 3, "SEGMENT": 4}
    # 索引转换
    trans = {"当前值":"Now", "平均值":"Avg", "最小值":"Min", "最大值":"Max", "采样数":"Count"}

    datas = {"SMSR":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "OSNR":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "POWER":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "PK LEVEL":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "PEAK WL":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "sigma":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "Ksigma":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "20db WIDTH":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "CTR WL":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "MODE OFFSET":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}}
    now_datas = {}

    isconnected = False
    continue_reading = False
    isrecording = False

    tab_update_signal = QtCore.pyqtSignal()
    updatePlot = QtCore.pyqtSignal()
    handler_data = QtCore.pyqtSignal(list)
    save_signal = QtCore.pyqtSignal()

    save_queue = Queue()

    def __init__(self, parent=None):
        super(Yokogawa_A6370E, self).__init__(parent)
        self.setupUi(self)
        self.retranslateUi(self)
        configeditor()
        config = read_config("device")
        self.address = config["address"]
        self.port = config["port"]
        config = read_config("server")
        self.AutoSystem = TCPServer(address=config["address"], port=config["port"], func=self.AutoControl)
        self.AutoSystem.start()
        self.AutoSystem.info_signal.connect(self.update_info)
        self.read_thread = threading.Thread(target=self.data_thread)
        self.tab = None
        self.model = QStandardItemModel()
        self.tabInit()
        d = {"SMSR":[]}
        self.Plot = MyPlot(d, 5000)
        self.Plot_layout.addWidget(self.Plot)
        self.initBtn()
        self.disable_btn()
        self.tab_update_signal.connect(self.update_tab)
        self.handler_data.connect(lambda data : self.data_handler(data))
        self.updatePlot.connect(self.updatePlot_callback)
        self.save_signal.connect(self.save_value_queue)
        self.save_thread = threading.Thread(target=self.save_data)
        self.save_thread.start()
        self.version.setText(VERSION)
        self.version.clicked.connect(self.showAbout)
        self.setWindowTitle("横河光谱仪控制台 " + VERSION)
        self.tab_update_signal.emit()

    def AutoControl(self, data):
        try:
            cmd = json.loads(data)
        except (json.JSONDecodeError, ValueError) as e:
            return [False, "", "Invalid JSON command"]

        opcode_handler_map = {
            "AutoSet": lambda: self.AutoSet(cmd["parameter"]["Center_wave"]),
            "StartSweep": lambda: self.sweep_callback(cmd["parameter"]["Type"]),
            "Record": lambda: self.record_control(cmd["parameter"]["Control"]),
            "Abort": self.abort,
            "GetValue": lambda: self.getValues(cmd["parameter"]["Keys"], cmd["parameter"]["Needs"]),
            "ConnectDevice": self.connect_control,
            "check":self.check
        }

        handler = opcode_handler_map.get(cmd["opcode"])
        if handler:
            try:
                result = handler()
                return result
            except Exception as e:
                return [False, "", str(e)]
        else:
            return [False, "", "Unknown command"]
        
    def check(self):
        return [True, VERSION, ""]
    
    def record_control(self, con):
        if con == "Start":
            self.start_record()
        elif con == "Stop":
            self.stop_record()
        elif con == "Clean":
            self.clean_data()
        return [True, "", ""]

    def getValues(self, keys:list|str, needs:list|str):
        outer_keys = []
        inner_keys = []
        if isinstance(keys, str):
            outer_keys.append(keys)
        else:
            outer_keys = keys
        if isinstance(needs, str):
            inner_keys.append(needs)
        else:
            inner_keys = needs
        values = {
            k: {self.trans[ik]: iv for ik, iv in v.items() if self.trans.get(ik, ik) in inner_keys}
            for k, v in self.datas.items()
            if k in outer_keys
        }
        return [True, values, ""]
    
    def initBtn(self):
        self.Connect_Btn.clicked.connect(self.connect_to_device)
        self.Disconnect_Btn.clicked.connect(self.disconnct_from_device)
        self.Auto_sweep.clicked.connect(lambda: self.sweep_callback("AUTO"))
        self.Single_sweep.clicked.connect(lambda: self.sweep_callback("SINGLE"))
        self.Repeat_sweep.clicked.connect(lambda: self.sweep_callback("REPEAT"))
        self.Abort_sweep.clicked.connect(self.abort)
        self.Auto1540.clicked.connect(lambda x: self.AutoSet(1540.55))
        self.Auto1563.clicked.connect(lambda x: self.AutoSet(1563.04))
        self.Send_Center_wave.clicked.connect(lambda: self.Send_Setcommand(self.set_center_wave, self.Center_wave.text()))
        self.Send_Span_wave.clicked.connect(lambda: self.Send_Setcommand(self.set_span_wave, self.Span_wave.text()))
        self.Send_resolution.clicked.connect(lambda: self.Send_Setcommand(self.set_resolution, self.resolution.text()))
        self.start.clicked.connect(self.start_record)
        self.stop.clicked.connect(self.stop_record)
        self.clear.clicked.connect(self.clean_data)

    def disable_btn(self):
        self.Auto1540.setEnabled(False)
        self.Auto1563.setEnabled(False)
        self.Send_Center_wave.setEnabled(False)
        self.Send_Span_wave.setEnabled(False)
        self.Send_resolution.setEnabled(False)
        self.Auto_sweep.setEnabled(False)
        self.Single_sweep.setEnabled(False)
        self.Repeat_sweep.setEnabled(False)
        self.Abort_sweep.setEnabled(False)
        self.start.setEnabled(False)
        self.stop.setEnabled(False)
        self.clear.setEnabled(False)

    def enable_btn(self):
        self.Auto1540.setEnabled(True)
        self.Auto1563.setEnabled(True)
        self.Send_Center_wave.setEnabled(True)
        self.Send_Span_wave.setEnabled(True)
        self.Send_resolution.setEnabled(True)
        self.Auto_sweep.setEnabled(True)
        self.Single_sweep.setEnabled(True)
        self.Repeat_sweep.setEnabled(True)
        self.Abort_sweep.setEnabled(True)
        self.start.setEnabled(True)
        self.stop.setEnabled(True)
        self.clear.setEnabled(True)

    def start_record(self):
        self.update_info("开始记录")
        if not self.isrecording:
            self.isrecording = True
            self.startTime = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            self.start.setEnabled(False)
            self.stop.setEnabled(True)

    def stop_record(self):
        self.update_info("停止记录")
        if self.isrecording:
            self.isrecording = False
            self.start.setEnabled(True)
            self.stop.setEnabled(False)

    def clean_data(self):
        self.update_info("清除数据")
        self.model.clear()
        self.Plot.clearData()
        self.datas = {"SMSR":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "OSNR":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "POWER":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "PK LEVEL":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "PEAK WL":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "sigma":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "Ksigma":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "20db WIDTH":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "CTR WL":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}, \
             "MODE OFFSET":{"当前值":-1, "最小值":-1, "最大值":-1, "sum":0, "平均值":-1, "采样数":0}}
        self.tab_update_signal.emit()

    def AutoSet(self, center_wave):
        self.set_center_wave(center_wave)
        self.Center_wave.setText(str(center_wave))
        self.set_span_wave(0.3)
        self.Span_wave.setText("0.3")
        self.set_resolution(0.02)
        self.resolution.setText("0.02")
        self.update_info(f"自动设置完成,中心波长{center_wave}")
        return [True, "", ""]

    def Send_Setcommand(self, func=lambda x: x, arg=None):
        if self.isconnected:
            if arg == '':
                QMessageBox.warning(self, "发送失败", "请输入变量!", QMessageBox.Yes)
            else:
                func(float(arg))
        
    def set_center_wave(self, center_wave):
        self.device.write(f":SENSe:WAVelength:CENTer {center_wave}NM")

    def set_span_wave(self, span_wave):
        self.device.write(f":SENSe:WAVelength:SPAN {span_wave}NM")

    def set_resolution(self, resolution):
        self.device.write(f":SENSE:BANDWIDTH:RESOLUTION {resolution}NM")

    def sweep_callback(self, mode):
        self.abort()
        self.device.write(f":INITiate:SMODe {self.sweep_mode[mode]}")
        self.initiate_sweep()
        if mode == "SINGLE":
            self.set_calculateMode("DFBLd")
            self.calculate_data()
            self.continue_reading = False
            if self.read_thread.is_alive():
                self.read_thread.join()
            self.handler_data.emit([float(i) for i in self.getdata().split(",")])
            self.tab_update_signal.emit()
            self.update_info("单次扫描完成")

        elif mode == "REPEAT":
            if self.continue_reading == False:
                self.set_calculateMode("DFBLd")
                self.calculate_data()
                if (not self.read_thread.is_alive()) and self.continue_reading == False:
                    self.continue_reading = True
                    self.read_thread = threading.Thread(target=self.data_thread)
                    self.read_thread.start()
                self.update_info("重复扫描开始")

        elif mode == "AUTO":
            self.set_calculateMode("DFBLd")
            self.calculate_data()
            self.update_info("自动扫描开始")

        return [True, "", ""]


    def initiate_sweep(self):
        self.device.write(":INITiate:IMMediate")

    def abort(self):
        self.update_info("扫描中止")
        self.device.write(":ABORt")
        if self.read_thread.is_alive():
            self.continue_reading = False
            self.read_thread.join()
            return [True, "", ""]
        else:
            return [False, "", ""]

    def set_calculateMode(self, mode):
        self.device.write(f":CALCULATE:CATegory {mode}")

    def calculate_data(self):
        self.device.write(":CALCULATE:IMMediate")

    def getdata(self):
        try:
            # 使用更高效的读写组合
            self.device.write(":CALCulate:DATA:DFBLd?")
            # 设置更短的超时时间
            return self.device.read(timeout=0.5)  # 50ms超时
        except Exception as e:
            print(f"Error reading data: {e}")
            return None

    def connect_to_device(self):
        try:
            result =  self.connect_control()
            if result[0]:
                QMessageBox.information(self, "连接成功", "连接成功！", QMessageBox.Yes)
                return True
            else:
                QMessageBox.warning(self, "连接失败", "连接失败！", QMessageBox.Yes)
                return False
        except Exception as e:
            QMessageBox.warning(self, "连接失败", f"连接失败！\n{e}", QMessageBox.Yes)
            print(e)
            return False
    
    def connect_control(self):
        if not self.isconnected:
            self.device = TCPClient(self.address, self.port)
            self.device.start()
            self.device.write("OPEN \"anonymous\"")
            buffer = self.device.read()
            print(buffer)
            if "AUTHENTICATE CRAM-MD5." in buffer:
                self.device.write("a")
            buffer = self.device.read()
            print(buffer)
            if "ready" in buffer:
                self.isconnected = True
                print("Connected to AQ6370")
                self.set_calculateMode("DFBLd")
                self.calculate_data()
                self.handler_data.emit([float(i) for i in self.getdata().split(",")])
                self.tab_update_signal.emit()
                self.enable_btn()
                self.update_info("连接成功")
                return [True, "", ""]
            else:
                self.update_info("连接失败")
                return [False, "", ""]
        else:
            self.update_info("已连接")
            return [True, "", ""]
        
    # def data_thread(self):
    #     # print(f"A:{self.isconnected}, {self.continue_reading}")
    #     if not os.path.exists("./Record"):
    #         os.mkdir("./Record")
    #     counter = 0
    #     while self.isconnected and self.continue_reading:
    #         try:
    #             # a = time.time()
    #             counter += 1
    #             # print(f"B:{self.isconnected}, {self.continue_reading}")
    #             data = self.getdata()
    #             if data == None:
    #                 print("No data")
    #                 continue
    #             data = data.split(",")
    #             data = [float(i) for i in data]
    #             self.handler_data.emit(data)
    #             if self.isrecording:
    #                 self.updatePlot.emit()
    #                 self.save_signal.emit()
    #             if counter % 10 == 0:
    #                 self.tab_update_signal.emit()
    #                 counter = 0
    #             # print(time.time()-a)
    #         except Exception as e:
    #             print(e)
    #             break
    #         time.sleep(0.01)


    def data_thread(self):
        if not os.path.exists("./Record"):
            os.mkdir("./Record")
        
        # 使用更高效的循环结构
        batch_size = 100  # 每处理10个数据点更新一次UI
        data_buffer = 0
        # c = 0
        start_time = time.time() * 1000
        # a = time.time() * 1000
        while self.isconnected and self.continue_reading:
            now_time = time.time() * 1000
            # if now_time - a >= 1000:
            #     print(f"Data rate: {c}Hz")
            #     c = 0
            #     a = now_time
            if now_time - start_time >= 8:
                start_time = now_time
                try:
                    start_time = time.perf_counter()
                    
                    # 获取数据
                    data = self.getdata()
                    if data is None:
                        continue
                    # c += 1
                        
                    # 快速转换数据
                    data = [float(x) for x in data.split(",")]
                    data_buffer += 1
                    
                    # 处理数据
                    self.handler_data.emit(data)
                    if self.isrecording:
                        self.save_signal.emit()
                    
                    # 批量处理记录和绘图
                    if data_buffer >= batch_size:
                        self.tab_update_signal.emit()
                        if self.isrecording:
                            self.updatePlot.emit()
                        data_buffer = 0
                except Exception as e:
                    print(f"Error in data thread: {e}")
                    break

    def data_handler(self, data):
        # 预计算转换因子
        nm_conversion = 1e9
        nm_keys = {"PEAK WL", "sigma", "Ksigma", "20db WIDTH", "CTR WL", "MODE OFFSET"}
        
        for key, idx in self.dataNames.items():
            if key in nm_keys:
                data[idx] *= nm_conversion
        
        # 使用字典预计算
        for key, item_info in self.item.items():
            current_val = data[self.dataNames[key]]
            self.datas[key]["当前值"] = current_val
            self.now_datas[key] = current_val
            
            if self.isrecording:
                data_entry = self.datas[key]
                # 更新最小最大值
                data_entry["最小值"] = min(data_entry["最小值"], current_val) if data_entry["最小值"] != -1 else current_val
                data_entry["最大值"] = max(data_entry["最大值"], current_val) if data_entry["最大值"] != -1 else current_val
                # 更新总和和计数
                data_entry["sum"] += current_val
                data_entry["采样数"] += 1
                # 计算平均值
                data_entry["平均值"] = data_entry["sum"] / data_entry["采样数"]


    # def update_tab(self):
    #     for key, value in self.item.items():
    #         for key1, value1 in self.datas[key].items():
    #             if key1 in self.header:
    #                 self.tab.setItem(self.item[key], self.header[key1], QStandardItem("{:.4f}".format(value1)))

    def update_tab(self):
        """更新表格数据"""
        # 清空现有数据但保留表头
        self.model.clear()
        
        # 设置表头 (水平: 指标名称，垂直: 统计项)
        headers = ['指标'] + list(self.datas[next(iter(self.datas))].keys())
        self.model.setHorizontalHeaderLabels(headers)
        
        # 填充数据
        for param_name, values in self.datas.items():
            row_items = [QStandardItem(param_name)]  # 第一列显示参数名
            for stat_name, value in values.items():
                item = QStandardItem(str(value))
                item.setTextAlignment(Qt.AlignCenter)
                item.setEditable(False)
                
                if isinstance(value, float):
                    item.setData("%.4f" % value, Qt.DisplayRole)
                
                row_items.append(item)
            self.model.appendRow(row_items)

    # def updatePlot_callback(self):
    #     d = {}
    #     for key, value in self.item.items():
    #         d[key] = self.datas[key]["当前值"]
    #     self.Plot.update_signal.emit(d)

    def updatePlot_callback(self):
        self.Plot.update_signal.emit({"SMSR":self.now_datas["SMSR"]})
        
    # def save_data(self):
    #     if not os.path.exists(f"./Record/Record_{self.startTime}.csv"):
    #         with open(f"./Record/Record_{self.startTime}.csv", "w") as f:
    #             f.write("时间,")
    #             for key in self.item.keys():
    #                 f.write(key + ",")
    #             f.write("\n")
    #     with open(f"./Record/Record_{self.startTime}.csv", "a") as f:
    #         f.write(datetime.now().strftime("%Y-%m-%d_%H:%M:%S.%f") + ",")
    #         for key in self.item.keys():
    #             f.write("{:.4f},".format(self.datas[key]["当前值"]))
    #         f.write("\n")

    def save_value_queue(self):
        values = self.now_datas.values()
        self.save_queue.put([datetime.now().strftime("%Y-%m-%d_%H:%M:%S.%f"), *values])

    def save_data(self):
        while True:
            if self.isrecording:
                for i in range(self.save_queue.qsize()):
                    try:
                        file_path = f"./Record/Record_{self.startTime}.csv"
                        if not os.path.exists(file_path):
                            with open(file_path, "w") as f:
                                f.write("时间,")
                                f.write(",".join(self.item.keys()))
                                f.write("\n")
                        with open(file_path, "a") as f:
                            timestamp, *values = self.save_queue.get()
                            f.write(timestamp + ",")
                            f.write(",".join(f"{value:.4f}" for value in values))
                            f.write("\n")
                    except Exception as e:
                        print(f"Error saving data: {e}")
            time.sleep(0.1)

    def disconnct_from_device(self, close_event=False):
        if self.isconnected:
            self.abort()
            self.isconnected = False
            self.device.write("CLOSE")
            self.disable_btn()
            self.update_info("断开连接")
            QMessageBox.information(self, "断开连接", "断开连接成功！", QMessageBox.Yes)
        else:
            if not close_event:
                self.update_info("无法断开，尚未连接")
                QMessageBox.warning(self, "断开连接", "尚未连接！", QMessageBox.Yes)
        
    def tabInit(self):
        self.analysis.setModel(self.model)

        # 表格样式优化
        self.analysis.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.analysis.verticalHeader().setVisible(False)
        self.analysis.setAlternatingRowColors(True)

    def update_info(self, info):
        self.info.append(datetime.now().strftime("%Y-%m-%d_%H:%M:%S") + " " + info + "\r\n")
        print(datetime.now().strftime("%Y-%m-%d_%H:%M:%S") + " " + info + "\r\n")

    def showAbout(self):
        # 读取 CSV 文件
        if not os.path.exists("Confiles\\更新内容.csv"):
            df = pd.DataFrame(columns=["版本号", "更新内容"])
        else:
            df = pd.read_csv("Confiles\\更新内容.csv", header=None, names=["版本号", "更新内容"])
        # 将 DataFrame 转换为 HTML 表格字符串
        html_table = df.to_html(index=False, border=1)
        # 创建关于窗口
        aboutWin = QtWidgets.QDialog(self)
        aboutWin.setWindowTitle("关于")
        aboutWin.resize(400, 300)
        aboutWin.setStyleSheet("background-color: #FFFFFF;color: #000000;font: 12pt \"微软雅黑\";")
        # 创建 QTextEdit 控件
        aboutText = QtWidgets.QTextEdit(aboutWin)
        aboutText.setReadOnly(True)
        aboutText.setHtml(html_table)  # 设置 HTML 内容
        # 使用布局管理器
        layout = QtWidgets.QVBoxLayout(aboutWin)
        layout.addWidget(aboutText)  # 将 QTextEdit 添加到布局中
        # 设置布局的边距（可选）
        layout.setContentsMargins(10, 10, 10, 10)
        # 显示窗口
        aboutWin.show()

    def closeEvent(self, event):
        reply = QtWidgets.QMessageBox.question(self,
                                               '本程序',
                                               "是否要退出程序？",
                                               QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                                               QtWidgets.QMessageBox.No)
        if reply == QtWidgets.QMessageBox.Yes:
            event.accept()
            self.disconnct_from_device(True)
            os._exit(0)
        else:
            event.ignore()
        


