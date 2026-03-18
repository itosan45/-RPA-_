import os
import subprocess
import sys
import shutil

def build():
    print("Building RPA Desktop Application...")
    
    # プロジェクトのルートディレクトリを取得
    project_root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_root)
    
    # 出力ディレクトリのクリーンアップ
    for folder in ['build', 'dist']:
        if os.path.exists(folder):
            shutil.rmtree(folder)
            
    # PyInstallerのコマンド構築
    # --noconsole: コンソールウィンドウを表示しない
    # --onefile: 1つの実行ファイルにまとめる
    # --add-data: データフォルダを含める (Windows形式: "source;dest")
    # --name: 実行ファイルの名前
    
    cmd = [
        "pyinstaller",
        "--noconsole",
        "--onefile",
        "--windowed",
        "--name=LocalRPA_App",
        "--add-data=data;data",
        "--add-data=src;src",
        "src/main.pyw"
    ]
    
    print(f"Running command: {' '.join(cmd)}")
    
    try:
        subprocess.run(cmd, check=True)
        print("\nBuild successful!")
        print(f"Executable can be found in: {os.path.join(project_root, 'dist')}")
    except subprocess.CalledProcessError as e:
        print(f"\nBuild failed with error: {e}")
    except FileNotFoundError:
        print("\nError: PyInstaller not found. Please install it using 'pip install pyinstaller'.")

if __name__ == "__main__":
    build()
