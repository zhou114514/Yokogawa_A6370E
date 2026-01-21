from PyQt5 import QtWidgets
import sys
from Yokogawa_A6370E import Yokogawa_A6370E

if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    MainWindow = Yokogawa_A6370E()
    MainWindow.show()
    sys.exit(app.exec_())