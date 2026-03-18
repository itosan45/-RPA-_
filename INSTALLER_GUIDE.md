# 社内配布用インストーラー作成ガイド

本アプリケーションを社内配布用に「Setup.exe」形式のインストーラーとしてパッケージングする手順を説明します。

## 1. 実行ファイル（.exe）の生成

まず、Python環境がないPCでも動作するように、すべての依存関係を1つの実行ファイルにまとめます。

### 手順
1.  コマンドプロンプトを開き、プロジェクトのルートディレクトリに移動します。
2.  以下のビルドスクリプトを実行します。
    ```bash
    python build_dist.py
    ```
3.  完了後、`dist/LocalRPA_App.exe` が生成されます。これがアプリケーション本体です。

---

## 2. インストーラー（Setup.exe）の作成

単一の .exe ファイルだけでも配布可能ですが、デスクトップにショートカットを作成したり、インストール先を指定したりする「インストーラー形式」にするには、以下のツールを使用することをお勧めします。

### 推奨ツール: Inno Setup (無料・高機能)
[Inno Setup ダウンロード](https://jrsoftware.org/isdl.php)

#### Inno Setup での設定手順
1.  Inno Setup を起動し、「Create a new script file using the Script Wizard」を選択します。
2.  **Application Information**: アプリ名（社内業務RPAツール など）、バージョン、会社名を入力します。
3.  **Application Files**: 
    -   `Application main executable file`: `dist/LocalRPA_App.exe` を選択します。
    -   `Other application files`: `data/` フォルダなどを追加します。
4.  **Application Icons**: 「Create a desktop shortcut」にチェックを入れます。
5.  **Compiler Settings**: 出力先フォルダと、インストーラーの名前（例: `LocalRPA_Setup`）を指定します。
6.  ウィザードを完了し、スクリプトを実行（Compile）すると、配布用の `Setup.exe` が生成されます。

---

## 3. 配布時の注意点

### セキュリティソフトの警告
自作の .exe ファイルは、Windows Defender やウイルス対策ソフトによって「不明な発行元」として警告が表示されることがあります。
-   **対策**: 社内配布の場合は、事前に情報システム部門に相談し、ホワイトリストへの登録や、社内証明書によるデジタル署名を検討してください。

### 依存コンポーネント
-   **Web操作 (Selenium)**: 配布先のPCに Google Chrome がインストールされている必要があります。
-   **OCR機能**: OCRを使用する場合は、配布先PCに [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) をインストールし、パスを通しておく必要があります。
-   **初回起動確認**: 配布前に `LocalRPA_App.exe` を実際に起動し、日本語UI表示と保存先 `data/` の生成を確認してください。

---

## 4. ポータブル版としての配布
インストーラーを使わず、`dist/LocalRPA_App.exe` を共有フォルダに置くだけでも、ユーザーはそれをコピーしてデスクトップに貼り付けるだけで使用可能です。小規模な配布であれば、この方法が最も簡単です。
