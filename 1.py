from PyQt5.QtWidgets import QApplication, QMainWindow, QTableView, QHeaderView
from PyQt5.QtGui import QStandardItemModel, QStandardItem
from PyQt5.QtCore import Qt
import random
import sys

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        
        # 初始化数据模型
        self.model = QStandardItemModel()
        self.init_ui()
        
        # 初始数据加载
        self.update_data(datas)
        
    def init_ui(self):
        # 设置表格模型
        self.table = QTableView()
        self.table.setModel(self.model)
        
        # 表格样式优化
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        
        self.setCentralWidget(self.table)
        self.setWindowTitle('实时数据监控表')
        self.resize(800, 400)
    
    def update_data(self, new_data):
        """更新表格数据"""
        # 清空现有数据但保留表头
        self.model.clear()
        
        # 设置表头 (水平: 指标名称，垂直: 统计项)
        headers = ['指标'] + list(new_data[next(iter(new_data))].keys())
        self.model.setHorizontalHeaderLabels(headers)
        
        # 填充数据
        for param_name, values in new_data.items():
            row_items = [QStandardItem(param_name)]  # 第一列显示参数名
            for stat_name, value in values.items():
                item = QStandardItem(str(value))
                item.setTextAlignment(Qt.AlignCenter)
                
                # 可选：对特定值设置颜色（例如负值显示红色）
                if isinstance(value, (int, float)) and value < 0:
                    item.setForeground(Qt.red)
                
                row_items.append(item)
            self.model.appendRow(row_items)

# 示例数据
datas = {
    "SMSR": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0},
    "OSNR": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0},
    "POWER": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0},
    "PK LEVEL": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0},
    "PEAK WL": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0},
    "sigma": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0},
    "Ksigma": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0},
    "20db WIDTH": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0},
    "CTR WL": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0},
    "MODE OFFSET": {"当前值": -1, "最小值": -1, "最大值": -1, "sum": 0, "平均值": -1, "采样数": 0}
}

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    
    # 模拟定时更新数据（实际使用时替换为您的数据更新逻辑）
    def simulate_update():
        new_data = datas.copy()
        for param in new_data.values():
            param["当前值"] = random.uniform(-10, 100)
            param["采样数"] += 1
        window.update_data(new_data)
    
    # 启动定时器（1秒更新10次）
    from PyQt5.QtCore import QTimer
    timer = QTimer()
    timer.timeout.connect(simulate_update)
    timer.start(100)  # 100ms = 10Hz
    
    sys.exit(app.exec_())