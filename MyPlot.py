import numpy as np
import pyqtgraph as pg
from PyQt5.QtCore import QThread, pyqtSignal, Qt

pg.setConfigOption('background', 'w')  # 白底黑线
pg.setConfigOption('foreground', 'k')


class MyPlot(pg.GraphicsLayoutWidget):
    dataDict = {}
    posDict = {}
    NowPlotNo = 0
    update_signal = pyqtSignal(dict)

    # dataLen = 0

    def __init__(self, dataDict, dataLen=30):  # dataLen是显示的数据最大个数
        super(MyPlot, self).__init__()
        self.dataDict = dataDict

        self.dataLen = dataLen
        self.autorange_counter = 0  # 计数器，控制autoRange调用频率
        self.autorange_interval = 20  # 每20次更新才调用一次autoRange
        
        for k, v in dataDict.items():
            self.posDict[k] = 0
            if type(v) == list:
                self.dataDict[k] = np.array(v)
            elif type(v) == np.ndarray:
                self.dataDict[k] = v

        self.plot1 = self.addPlot()
        self.plot1.enableAutoRange(axis='y', enable=True)  # 只启用Y轴自动范围
        self.plot1.setAutoVisible(y=True)
        
        key = list(self.dataDict.keys())[self.NowPlotNo]
        self.plot1.setTitle(key, **{"font-family": "微软雅黑", 'font-size': '12pt'})
        self.update_signal.connect(self.updateData)
        self.curve = self.plot1.plot(self.dataDict[key], pen=pg.mkPen({'color': (0, 0, 255), 'width': 4}))

        pass

    def mousePressEvent(self, ev):
        return

    def mouseDoubleClickEvent(self, ev):
        self.NowPlotNo = (self.NowPlotNo + 1) % len(self.dataDict)
        key = list(self.dataDict.keys())[self.NowPlotNo]
        self.plot1.setTitle(key, **{"font-family": "微软雅黑", 'font-size': '20pt'})

        data1 = self.dataDict[key]
        self.curve.setData(data1)
        self.posDict[key] = 0
        self.curve.setPos(self.posDict[key], 0)

    def updateData(self, dataAddDict):
        for k, v in dataAddDict.items():
            if len(self.dataDict[k]) < self.dataLen:
                self.dataDict[k] = np.append(self.dataDict[k], v)
            else:
                self.dataDict[k][:-1] = self.dataDict[k][1:]
                self.dataDict[k][-1] = v
                self.posDict[k] += 1

        key = list(self.dataDict.keys())[self.NowPlotNo]
        data1 = self.dataDict[key]
        self.curve.setData(data1)
        self.curve.setPos(self.posDict[key], 0)
        
        # 优化：降低autoRange调用频率，显著提升性能
        self.autorange_counter += 1
        if self.autorange_counter >= self.autorange_interval:
            self.plot1.autoRange()
            self.autorange_counter = 0

    def clearData(self):
        for k, v in self.dataDict.items():
            self.dataDict[k] = np.array([])
            self.posDict[k] = 0
        key = list(self.dataDict.keys())[self.NowPlotNo]
        self.curve.setData(self.dataDict[key])
        self.curve.setPos(self.posDict[key], 0)
        self.plot1.autoRange()



# if __name__ == '__main__':
#     import sys
#     import time
#     from PyQt5.QtWidgets import QApplication
#     from PyQt5 import QtCore, QtGui, QtWidgets

#     app = QApplication(sys.argv)
#     win = QtWidgets.QMainWindow()
#     win.resize(800, 600)
#     win.setWindowTitle('MyPlot')
#     central_widget = QtWidgets.QWidget(win)
#     layout = QtWidgets.QHBoxLayout(central_widget)
#     plot = MyPlot({'A': [1, 2, 3, 4, 5], 'B': [2, 3, 4, 5, 6]})
#     layout.addWidget(plot)
#     win.setCentralWidget(central_widget)
#     win.show()
#     time.sleep(5)
#     plot.updateData({'A': [6, 7, 8, 9, 10], 'B': [3, 4, 5, 6, 7]})
#     time.sleep(10)
#     plot.clearData()
#     sys.exit(app.exec_())
