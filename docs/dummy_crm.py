from flask import Flask, render_template_string, request, redirect, url_for, session

app = Flask(__name__)
app.secret_key = 'supersecretkey_ai_v2'

# --- NEW: Detailed, structured dummy data for a single customer ---
CUSTOMER_DATA = {
    "株式会社サンプル商事": {
        "info": {
            "name": "株式会社サンプル商事",
            "address": "東京都中央区日本橋1-2-3",
            "phone": "03-1234-5678",
            "担当者": "山田太郎"
        },
        "deals": [
            {"id": "deal001", "name": "次世代AIアシスタント導入案件", "stage": "提案中", "amount": 5000000},
            {"id": "deal002", "name": "RPAツールライセンス更新", "stage": "受注済み", "amount": 1200000}
        ],
        "contracts": [
            {"id": "cont001", "name": "RPAツール年間保守契約", "status": "有効", "order_amount": 1200000, "expires_in_days": 45},
            {"id": "cont002", "name": "旧システム保守契約", "status": "期限切れ", "order_amount": 800000, "expires_in_days": -180}
        ]
    }
}

# --- HTML Templates ---

# MODIFIED: Added autocomplete="off" to prevent browser interference
LOGIN_TEMPLATE = '''
<!doctype html><html><head><title>Dummy CRM Login</title></head><body>
  <h2>Dummy CRM Login</h2><form method="post" autocomplete="off">
    Username: <input type="text" name="username" value="user" autocomplete="off"><br>
    Password: <input type="password" name="password" value="password" autocomplete="new-password"><br>
    <input type="submit" value="Login">
  </form>{% if error %}<p style="color:red;">{{ error }}</p>{% endif %}
</body></html>
'''

HOME_TEMPLATE = '''
<!doctype html><html><head><title>Dummy CRM Home</title></head><body>
  <h2>Home</h2><p>Welcome!</p>
  <p><a href="{{ url_for('customer_info_page', customer_name='株式会社サンプル商事') }}">顧客「株式会社サンプル商事」のページへ</a></p>
  <a href="{{ url_for('logout') }}">Logout</a>
</body></html>
'''

# --- NEW: Combined Page Templates (Fix for render_template_string) ---

LAYOUT_AND_INFO_TEMPLATE = '''
<!doctype html><html><head><title>{{ title }}</title>
<style>
    body { font-family: sans-serif; }
    .tabs { border-bottom: 1px solid #ccc; padding-bottom: 10px; margin-bottom: 20px; }
    .tabs a { padding: 10px; text-decoration: none; border: 1px solid #ccc; border-bottom: none; }
    .tabs a.active { background-color: #eee; }
    .content { border: 1px solid #eee; padding: 20px; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
    th { background-color: #f2f2f2; }
</style>
</head><body>
  <h1 id="customer-name-header">{{ customer_name }}</h1>
  <nav class="tabs">
    <a href="{{ url_for('customer_info_page', customer_name=customer_name) }}" class="{{ 'active' if active_tab == 'info' }}">顧客情報</a>
    <a href="{{ url_for('customer_deals_page', customer_name=customer_name) }}" class="{{ 'active' if active_tab == 'deals' }}">商談情報</a>
    <a href="{{ url_for('customer_contracts_page', customer_name=customer_name) }}" class="{{ 'active' if active_tab == 'contracts' }}">契約情報</a>
  </nav>
  <div class="content">
    <h3>基本情報 <a href="{{ url_for('edit_customer_info', customer_name=customer_name) }}" style="font-size: 0.8em; margin-left: 15px;">編集</a></h3>
    <p><strong>住所:</strong> {{ data.address }}</p>
    <p><strong>電話番号:</strong> {{ data.phone }}</p>
    <p><strong>担当者:</strong> {{ data.担当者 }}</p>
  </div>
  <hr style="margin-top: 30px;">
  <a href="{{ url_for('home') }}">Back to Home</a>
</body></html>
'''

EDIT_INFO_TEMPLATE = '''
<!doctype html><html><head><title>顧客情報編集</title>
<style>
    body { font-family: sans-serif; }
    form { border: 1px solid #eee; padding: 20px; }
    input {{ width: 300px; padding: 5px; margin-bottom: 10px; }}
</style>
</head><body>
  <h2>{{ customer_name }} の情報編集</h2>
  <form method="post">
    <label>会社名:</label><br>
    <input type="text" name="name" value="{{ data.name }}"><br>
    <label>住所:</label><br>
    <input type="text" name="address" value="{{ data.address }}"><br>
    <label>電話番号:</label><br>
    <input type="text" name="phone" value="{{ data.phone }}"><br>
    <label>担当者:</label><br>
    <input type="text" name="担当者" value="{{ data.担当者 }}"><br>
    <input type="submit" value="更新">
  </form>
  <a href="{{ url_for('customer_info_page', customer_name=original_name) }}" style="margin-top: 20px; display: inline-block;">キャンセル</a>
</body></html>
'''

LAYOUT_AND_DEALS_TEMPLATE = '''
<!doctype html><html><head><title>{{ title }}</title>
<style>
    body { font-family: sans-serif; }
    .tabs { border-bottom: 1px solid #ccc; padding-bottom: 10px; margin-bottom: 20px; }
    .tabs a { padding: 10px; text-decoration: none; border: 1px solid #ccc; border-bottom: none; }
    .tabs a.active { background-color: #eee; }
    .content { border: 1px solid #eee; padding: 20px; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
    th { background-color: #f2f2f2; }
</style>
</head><body>
  <h1 id="customer-name-header">{{ customer_name }}</h1>
  <nav class="tabs">
    <a href="{{ url_for('customer_info_page', customer_name=customer_name) }}" class="{{ 'active' if active_tab == 'info' }}">顧客情報</a>
    <a href="{{ url_for('customer_deals_page', customer_name=customer_name) }}" class="{{ 'active' if active_tab == 'deals' }}">商談情報</a>
    <a href="{{ url_for('customer_contracts_page', customer_name=customer_name) }}" class="{{ 'active' if active_tab == 'contracts' }}">契約情報</a>
  </nav>
  <div class="content">
    <h3>商談一覧</h3>
    <table><tr><th>案件名</th><th>ステージ</th><th>金額</th></tr>
    {% for deal in data %}
      <tr><td>{{ deal.name }}</td><td>{{ deal.stage }}</td><td>¥{{ "{:,}".format(deal.amount) }}</td></tr>
    {% endfor %}
    </table>
  </div>
  <hr style="margin-top: 30px;">
  <a href="{{ url_for('home') }}">Back to Home</a>
</body></html>
'''

LAYOUT_AND_CONTRACTS_TEMPLATE = '''
<!doctype html><html><head><title>{{ title }}</title>
<style>
    body { font-family: sans-serif; }
    .tabs { border-bottom: 1px solid #ccc; padding-bottom: 10px; margin-bottom: 20px; }
    .tabs a { padding: 10px; text-decoration: none; border: 1px solid #ccc; border-bottom: none; }
    .tabs a.active { background-color: #eee; }
    .content { border: 1px solid #eee; padding: 20px; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
    th { background-color: #f2f2f2; }
</style>
</head><body>
  <h1 id="customer-name-header">{{ customer_name }}</h1>
  <nav class="tabs">
    <a href="{{ url_for('customer_info_page', customer_name=customer_name) }}" class="{{ 'active' if active_tab == 'info' }}">顧客情報</a>
    <a href="{{ url_for('customer_deals_page', customer_name=customer_name) }}" class="{{ 'active' if active_tab == 'deals' }}">商談情報</a>
    <a href="{{ url_for('customer_contracts_page', customer_name=customer_name) }}" class="{{ 'active' if active_tab == 'contracts' }}">契約情報</a>
  </nav>
  <div class="content">
    <h3>契約一覧</h3>
    <table><tr><th>契約名</th><th>ステータス</th><th>受注金額</th><th>契約満了まで</th></tr>
    {% for contract in data %}
      <tr><td>{{ contract.name }}</td><td>{{ contract.status }}</td><td>¥{{ "{:,}".format(contract.order_amount) }}</td><td>{{ contract.expires_in_days }} 日</td></tr>
    {% endfor %}
    </table>
  </div>
  <hr style="margin-top: 30px;">
  <a href="{{ url_for('home') }}">Back to Home</a>
</body></html>
'''

# --- Application Routes ---

@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST' and request.form['username'] == 'user' and request.form['password'] == 'password':
        session['username'] = request.form['username']
        return redirect(url_for('home'))
    return render_template_string(LOGIN_TEMPLATE)

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

@app.route('/home')
def home():
    if 'username' not in session: return redirect(url_for('login'))
    return render_template_string(HOME_TEMPLATE)

# --- NEW: Tabbed routes for the customer ---

@app.route('/customer/<customer_name>/info')
def customer_info_page(customer_name):
    if 'username' not in session: return redirect(url_for('login'))
    customer = CUSTOMER_DATA.get(customer_name)
    if not customer: return "Customer not found", 404
    
    return render_template_string(LAYOUT_AND_INFO_TEMPLATE, title=f"顧客情報: {customer_name}", 
                                  customer_name=customer_name, active_tab='info', data=customer['info'])

@app.route('/customer/<customer_name>/edit', methods=['GET', 'POST'])
def edit_customer_info(customer_name):
    if 'username' not in session: return redirect(url_for('login'))
    customer_data_entry = CUSTOMER_DATA.get(customer_name)
    if not customer_data_entry: return "Customer not found", 404

    if request.method == 'POST':
        original_name = customer_name
        new_name = request.form['name']
        
        # Update data in memory
        customer_data_entry['info']['name'] = new_name
        customer_data_entry['info']['address'] = request.form['address']
        customer_data_entry['info']['phone'] = request.form['phone']
        customer_data_entry['info']['担当者'] = request.form['担当者']

        # If the primary key (customer name) has changed, update the dictionary key
        if new_name != original_name:
            CUSTOMER_DATA[new_name] = CUSTOMER_DATA.pop(original_name)
            customer_name = new_name # for redirect

        return redirect(url_for('customer_info_page', customer_name=customer_name))

    return render_template_string(EDIT_INFO_TEMPLATE, customer_name=customer_name, 
                                  original_name=customer_name, data=customer_data_entry['info'])

@app.route('/customer/<customer_name>/deals')
def customer_deals_page(customer_name):
    if 'username' not in session: return redirect(url_for('login'))
    customer = CUSTOMER_DATA.get(customer_name)
    if not customer: return "Customer not found", 404

    return render_template_string(LAYOUT_AND_DEALS_TEMPLATE, title=f"商談情報: {customer_name}", 
                                  customer_name=customer_name, active_tab='deals', data=customer['deals'])

@app.route('/customer/<customer_name>/contracts')
def customer_contracts_page(customer_name):
    if 'username' not in session: return redirect(url_for('login'))
    customer = CUSTOMER_DATA.get(customer_name)
    if not customer: return "Customer not found", 404

    return render_template_string(LAYOUT_AND_CONTRACTS_TEMPLATE, title=f"契約情報: {customer_name}", 
                                  customer_name=customer_name, active_tab='contracts', data=customer['contracts'])

if __name__ == '__main__':
    print("AI-Driven Dummy CRM server (v2) is running on http://1.2.7.0.0.1:5000")
    app.run(debug=False)