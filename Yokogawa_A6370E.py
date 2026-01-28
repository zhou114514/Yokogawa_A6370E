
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
from PyQt5.QtWidgets import QMessageBox, QTableView, QHeaderView, QProgressDialog
from PyQt5.QtCore import Qt, QThread, pyqtSignal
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


class DeviceConnectThread(QThread):
    """设备连接线程，避免阻塞主界面"""
    connect_success = pyqtSignal()  # 连接成功信号
    connect_failed = pyqtSignal(str)  # 连接失败信号，携带错误信息
    connect_progress = pyqtSignal(str)  # 连接进度信号
    
    def __init__(self, parent, address, port):
        super().__init__()
        self.parent = parent
        self.address = address
        self.port = port
        self.device = None
        
    def run(self):
        """在后台线程中执行连接操作"""
        try:
            self.connect_progress.emit("正在连接设备...")
            
            # 创建TCP客户端并连接
            self.device = TCPClient(self.address, self.port, timeout=5)
            self.device.start()
            
            # 等待连接完成或失败（最多等待6秒）
            max_wait_time = 6.0
            start_time = time.time()
            while time.time() - start_time < max_wait_time:
                # 检查连接是否失败
                if self.device.connect_error is not None:
                    error_msg = self.device.connect_error
                    self.connect_failed.emit(error_msg)
                    return
                
                # 检查连接是否成功（flag为True表示已连接）
                if self.device.flag:
                    break
                    
                time.sleep(0.1)
            
            # 超时检查
            if not self.device.flag:
                error_msg = "连接超时：请检查设备是否开机、网线是否连接或IP地址是否正确"
                self.connect_failed.emit(error_msg)
                return
            
            self.connect_progress.emit("正在认证...")
            
            # 连接成功，继续认证
            self.device.write("OPEN \"anonymous\"")
            buffer = self.device.read(timeout=3)
            
            if buffer is None:
                error_msg = "设备无响应：连接已建立但设备未返回数据"
                self.connect_failed.emit(error_msg)
                return
                
            print(buffer)
            if "AUTHENTICATE CRAM-MD5." in buffer:
                self.device.write("a")
            buffer = self.device.read(timeout=3)
            
            if buffer is None:
                error_msg = "认证超时：设备未响应认证请求"
                self.connect_failed.emit(error_msg)
                return
                
            print(buffer)
            if "ready" in buffer:
                self.connect_progress.emit("正在初始化设备...")
                
                # 将device对象传递给父类
                self.parent.device = self.device
                self.parent.isconnected = True
                
                # 初始化设备
                self.parent.set_calculateMode("DFBLd")
                self.parent.calculate_data()
                data = self.parent.getdata()
                if data:
                    self.parent.handler_data.emit([float(i) for i in data.split(",")])
                
                self.connect_success.emit()
            else:
                error_msg = "认证失败：设备返回异常响应"
                self.connect_failed.emit(error_msg)
                
        except Exception as e:
            self.connect_failed.emit(f"连接异常：{str(e)}")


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
        self.table_items = {}  # 缓存表格items，避免重复创建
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
        
        # 连接线程相关
        self.connect_thread = None
        self.progress_dialog = None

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
        self.table_items.clear()  # 清除缓存，下次更新时会重新初始化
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
        """启动连接线程，不阻塞主界面"""
        if self.isconnected:
            QMessageBox.information(self, "提示", "设备已连接！", QMessageBox.Yes)
            return
        
        # 禁用连接按钮，防止重复点击
        self.Connect_Btn.setEnabled(False)
        
        # 创建进度对话框
        self.progress_dialog = QProgressDialog("正在连接设备...", "取消", 0, 0, self)
        self.progress_dialog.setWindowTitle("连接中")
        self.progress_dialog.setWindowModality(Qt.WindowModal)
        self.progress_dialog.setCancelButton(None)  # 不显示取消按钮
        self.progress_dialog.setMinimumDuration(0)  # 立即显示
        self.progress_dialog.show()
        
        # 创建并启动连接线程
        self.connect_thread = DeviceConnectThread(self, self.address, self.port)
        self.connect_thread.connect_success.connect(self.on_connect_success)
        self.connect_thread.connect_failed.connect(self.on_connect_failed)
        self.connect_thread.connect_progress.connect(self.on_connect_progress)
        self.connect_thread.start()
    
    def on_connect_progress(self, message):
        """更新连接进度"""
        if self.progress_dialog:
            self.progress_dialog.setLabelText(message)
    
    def on_connect_success(self):
        """连接成功的回调"""
        # 关闭进度对话框
        if self.progress_dialog:
            self.progress_dialog.close()
            self.progress_dialog = None
        
        # 启用按钮
        self.enable_btn()
        self.Connect_Btn.setEnabled(True)
        
        # 更新界面
        self.tab_update_signal.emit()
        self.update_info("连接成功")
        
        # 显示成功提示
        QMessageBox.information(self, "连接成功", "设备连接成功！", QMessageBox.Yes)
    
    def on_connect_failed(self, error_msg):
        """连接失败的回调"""
        # 关闭进度对话框
        if self.progress_dialog:
            self.progress_dialog.close()
            self.progress_dialog = None
        
        # 重新启用连接按钮
        self.Connect_Btn.setEnabled(True)
        
        # 更新日志
        self.update_info(f"连接失败：{error_msg}")
        
        # 显示错误提示
        QMessageBox.warning(self, "连接失败", f"{error_msg}", QMessageBox.Yes)
    
    def connect_control(self):
        """同步版本的连接方法，用于远程API调用"""
        if not self.isconnected:
            self.device = TCPClient(self.address, self.port, timeout=5)  # 设置5秒超时
            self.device.start()
            
            # 等待连接完成或失败（最多等待6秒）
            max_wait_time = 6.0
            start_time = time.time()
            while time.time() - start_time < max_wait_time:
                # 检查连接是否失败
                if self.device.connect_error is not None:
                    error_msg = self.device.connect_error
                    self.update_info(f"连接失败：{error_msg}")
                    return [False, "", error_msg]
                
                # 检查连接是否成功（flag为True表示已连接）
                if self.device.flag:
                    break
                    
                time.sleep(0.1)
            
            # 超时检查
            if not self.device.flag:
                error_msg = "连接超时：请检查设备是否开机、网线是否连接或IP地址是否正确"
                self.update_info(error_msg)
                return [False, "", error_msg]
            
            # 连接成功，继续认证
            self.device.write("OPEN \"anonymous\"")
            buffer = self.device.read(timeout=3)  # 设置3秒读取超时
            
            if buffer is None:
                error_msg = "设备无响应：连接已建立但设备未返回数据"
                self.update_info(error_msg)
                return [False, "", error_msg]
                
            print(buffer)
            if "AUTHENTICATE CRAM-MD5." in buffer:
                self.device.write("a")
            buffer = self.device.read(timeout=3)
            
            if buffer is None:
                error_msg = "认证超时：设备未响应认证请求"
                self.update_info(error_msg)
                return [False, "", error_msg]
                
            print(buffer)
            if "ready" in buffer:
                self.isconnected = True
                print("Connected to AQ6370")
                self.set_calculateMode("DFBLd")
                self.calculate_data()
                data = self.getdata()
                if data:
                    self.handler_data.emit([float(i) for i in data.split(",")])
                self.tab_update_signal.emit()
                # 注意：这里不调用enable_btn()，因为远程API调用不需要启用UI按钮
                self.update_info("连接成功")
                return [True, "", ""]
            else:
                error_msg = "认证失败：设备返回异常响应"
                self.update_info(error_msg)
                return [False, "", error_msg]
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
        
        # 优化的更新策略
        table_update_interval = 0.5  # 表格更新间隔（秒）- 降低频率减少卡顿
        plot_update_interval = 0.2  # 图表更新间隔（秒）- 20Hz刷新率
        
        last_table_update = time.perf_counter()
        last_plot_update = time.perf_counter()
        data_fetch_interval = 0.008  # 8ms数据获取间隔
        last_fetch_time = time.perf_counter()
        
        while self.isconnected and self.continue_reading:
            try:
                current_time = time.perf_counter()
                
                # 控制数据获取频率
                if current_time - last_fetch_time < data_fetch_interval:
                    time.sleep(0.001)  # 短暂休眠，避免CPU占用过高
                    continue
                
                last_fetch_time = current_time
                
                # 获取数据
                data = self.getdata()
                if data is None:
                    continue
                    
                # 快速转换数据
                data = [float(x) for x in data.split(",")]
                
                # 处理数据（更新内部数据结构）
                self.handler_data.emit(data)
                
                # 记录模式下保存数据
                if self.isrecording:
                    self.save_signal.emit()
                
                # 按时间间隔更新UI组件
                current_time = time.perf_counter()
                
                # 更新图表（频率较高）
                if self.isrecording and (current_time - last_plot_update >= plot_update_interval):
                    self.updatePlot.emit()
                    last_plot_update = current_time
                
                # 更新表格（频率较低，减少卡顿）
                if current_time - last_table_update >= table_update_interval:
                    self.tab_update_signal.emit()
                    last_table_update = current_time
                    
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
        """更新表格数据 - 优化版本：增量更新"""
        # 如果是第一次初始化表格
        if self.model.rowCount() == 0:
            self._init_table()
        else:
            # 增量更新：只更新变化的单元格
            self._update_table_cells()
    
    def _init_table(self):
        """初始化表格结构（仅第一次调用）"""
        self.model.clear()
        self.table_items.clear()
        
        # 设置表头
        stat_keys = list(self.datas[next(iter(self.datas))].keys())
        headers = ['指标'] + stat_keys
        self.model.setHorizontalHeaderLabels(headers)
        
        # 创建所有单元格并缓存引用
        for row_idx, (param_name, values) in enumerate(self.datas.items()):
            row_items = []
            
            # 第一列：参数名
            name_item = QStandardItem(param_name)
            name_item.setTextAlignment(Qt.AlignCenter)
            name_item.setEditable(False)
            row_items.append(name_item)
            
            # 其他列：统计值
            self.table_items[param_name] = {}
            for col_idx, (stat_name, value) in enumerate(values.items()):
                item = QStandardItem()
                item.setTextAlignment(Qt.AlignCenter)
                item.setEditable(False)
                
                # 格式化显示
                if isinstance(value, float):
                    item.setData("%.4f" % value, Qt.DisplayRole)
                else:
                    item.setData(str(value), Qt.DisplayRole)
                
                row_items.append(item)
                # 缓存item引用，用于后续快速更新
                self.table_items[param_name][stat_name] = item
            
            self.model.appendRow(row_items)
    
    def _update_table_cells(self):
        """增量更新表格单元格（只更新数据，不重建UI）"""
        # 暂时阻塞信号，批量更新后一次性触发重绘
        self.model.blockSignals(True)
        
        try:
            for param_name, values in self.datas.items():
                if param_name not in self.table_items:
                    continue
                    
                for stat_name, value in values.items():
                    if stat_name not in self.table_items[param_name]:
                        continue
                        
                    item = self.table_items[param_name][stat_name]
                    
                    # 只在值真正变化时更新
                    if isinstance(value, float):
                        new_text = "%.4f" % value
                    else:
                        new_text = str(value)
                    
                    # 避免不必要的UI更新
                    if item.text() != new_text:
                        item.setData(new_text, Qt.DisplayRole)
        finally:
            # 恢复信号，一次性触发视图更新
            self.model.blockSignals(False)
            # 手动通知视图数据已改变
            self.model.dataChanged.emit(
                self.model.index(0, 0),
                self.model.index(self.model.rowCount()-1, self.model.columnCount()-1)
            )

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
        


