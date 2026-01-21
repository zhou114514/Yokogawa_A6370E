import os
import sys
import configparser
if getattr(sys, 'frozen', False):
    application_path = os.path.dirname(os.path.abspath(sys.executable))
else:
    application_path = os.path.dirname(os.path.abspath(sys.argv[0]))

config_path = os.path.join(application_path, "config.ini")  

def configeditor():
    try:
        config = configparser.ConfigParser()
        
        # 检查配置文件是否存在
        if os.path.exists(config_path):
            config.read(config_path, encoding="utf-8")
            # return config
        else:
            config.add_section("device")
            config.set("device", "address", "192.168.22.200")
            config.set("device", "port", "10001")
            config.add_section("server")
            config.set("server", "address", "127.0.0.1")
            config.set("server", "port", "10001")

            with open(config_path, "w", encoding="utf-8") as f:
                config.write(f)
                print("配置文件已保存！")
                # return config
    except Exception as e:
        print(f"Error in configeditor: {e}")

def read_config(get_key):
    if os.path.exists(config_path):
        config = configparser.ConfigParser()
        with open(config_path, "r", encoding="utf-8") as f:
            config.read_file(f)
        return dict(config.items(get_key))
    else:
        return None