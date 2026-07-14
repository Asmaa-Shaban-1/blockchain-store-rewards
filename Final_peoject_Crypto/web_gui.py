import contextlib
import csv
import io

from flask import Flask, Response, jsonify, render_template_string, request
from web3.logs import DISCARD

from transaction_sender import (
    ADMIN,
    COIN_ADDRESS,
    CORE_ADDRESS,
    admin_add_reward,
    admin_batch_add,
    admin_batch_update,
    admin_mint_coins,
    admin_pause,
    admin_resume,
    admin_transfer_ownership,
    admin_update_reward,
    coin,
    core,
    get_user_name,
    is_registered,
    user_buy_reward,
    user_register,
    user_transfer_coins,
    w3,
)


ADMIN_PASSWORD = "crypto2024"
app = Flask(__name__)


def capture(func):
    buffer = io.StringIO()
    ok = False
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        try:
            result = func()
            ok = bool(result) if isinstance(result, bool) else True
        except Exception as exc:
            print(f"Error: {exc}")
    return ok, buffer.getvalue().strip() or "Done."


def require_admin(payload):
    if (payload.get("password") or "").strip() != ADMIN_PASSWORD:
        return False
    return True


def as_address(value):
    return w3.to_checksum_address((value or "").strip())


def as_int(value, name):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number")
    if number <= 0:
        raise ValueError(f"{name} must be positive")
    return number


def accounts():
    rows = []
    for index, address in enumerate(w3.eth.accounts, start=1):
        registered = is_registered(address)
        rows.append(
            {
                "index": index,
                "address": address,
                "name": get_user_name(address) if registered else "",
                "registered": registered,
                "rpc": coin.functions.balanceOf(address).call(),
                "eth": round(float(w3.from_wei(w3.eth.get_balance(address), "ether")), 4),
            }
        )
    return rows


def rewards():
    rows = []
    for reward_id in range(1, core.functions.rewardCount().call() + 1):
        try:
            name, cost = core.functions.getReward(reward_id).call()
            rows.append({"id": reward_id, "name": name, "cost": cost})
        except Exception:
            pass
    return rows


def contract_stats():
    tx_count = 0
    popular = {}
    for block_num in range(0, w3.eth.block_number + 1):
        block = w3.eth.get_block(block_num, full_transactions=True)
        for tx in block.transactions:
            if not tx["to"]:
                continue
            if tx["to"].lower() in (CORE_ADDRESS.lower(), COIN_ADDRESS.lower()):
                tx_count += 1
            if tx["to"].lower() == CORE_ADDRESS.lower():
                try:
                    receipt = w3.eth.get_transaction_receipt(tx.hash)
                    events = core.events.RewardPurchased().process_receipt(receipt, errors=DISCARD)
                    for event in events:
                        reward_id = event["args"]["id"]
                        popular[reward_id] = popular.get(reward_id, 0) + 1
                except Exception:
                    pass
    popular_rows = []
    for reward_id, count in sorted(popular.items(), key=lambda item: item[1], reverse=True):
        try:
            name, cost = core.functions.getReward(reward_id).call()
        except Exception:
            name, cost = f"Reward {reward_id}", "-"
        popular_rows.append({"id": reward_id, "name": name, "cost": cost, "count": count})
    return tx_count, popular_rows


def state_payload():
    tx_count, popular = contract_stats()
    return {
        "connected": w3.is_connected(),
        "block": w3.eth.block_number,
        "coreAddress": CORE_ADDRESS,
        "coinAddress": COIN_ADDRESS,
        "admin": core.functions.getAdmin().call(),
        "deployedAdmin": ADMIN,
        "paused": core.functions.paused().call(),
        "rewardCount": core.functions.rewardCount().call(),
        "totalSupply": coin.functions.totalSupply().call(),
        "contractTxCount": tx_count,
        "popular": popular,
        "accounts": accounts(),
        "rewards": rewards(),
    }


@app.get("/")
def index():
    return render_template_string(PAGE)


@app.get("/api/state")
def api_state():
    return jsonify(state_payload())


@app.post("/api/register")
def api_register():
    data = request.get_json(force=True)
    ok, message = capture(lambda: user_register((data.get("name") or "").strip(), as_address(data.get("account"))))
    return jsonify({"ok": ok, "message": message})


@app.post("/api/buy")
def api_buy():
    data = request.get_json(force=True)
    ok, message = capture(lambda: user_buy_reward(as_int(data.get("rewardId"), "Reward ID"), as_address(data.get("account"))))
    return jsonify({"ok": ok, "message": message})


@app.post("/api/transfer")
def api_transfer():
    data = request.get_json(force=True)
    ok, message = capture(lambda: user_transfer_coins(as_address(data.get("to")), as_int(data.get("amount"), "Amount"), as_address(data.get("account"))))
    return jsonify({"ok": ok, "message": message})


@app.post("/api/admin/<action>")
def api_admin(action):
    data = request.get_json(force=True)
    if not require_admin(data):
        return jsonify({"ok": False, "message": "Wrong admin password."}), 403
    sender = core.functions.getAdmin().call()
    if action == "add":
        ok, message = capture(lambda: admin_add_reward((data.get("name") or "").strip(), as_int(data.get("cost"), "Cost"), sender=sender))
    elif action == "update":
        ok, message = capture(lambda: admin_update_reward(as_int(data.get("rewardId"), "Reward ID"), (data.get("name") or "").strip(), as_int(data.get("cost"), "Cost"), sender=sender))
    elif action == "mint":
        ok, message = capture(lambda: admin_mint_coins(as_address(data.get("to")), as_int(data.get("amount"), "Amount"), sender=sender))
    elif action == "pause":
        ok, message = capture(lambda: admin_pause(sender=sender))
    elif action == "resume":
        ok, message = capture(lambda: admin_resume(sender=sender))
    elif action == "owner":
        ok, message = capture(lambda: admin_transfer_ownership(as_address(data.get("to")), sender=sender))
    elif action == "batch-add":
        names, costs = [], []
        for line in (data.get("lines") or "").splitlines():
            if not line.strip():
                continue
            name, cost = [part.strip() for part in line.split(",", 1)]
            names.append(name)
            costs.append(as_int(cost, "Cost"))
        ok, message = capture(lambda: admin_batch_add(names, costs, sender=sender))
    elif action == "batch-update":
        ids, names, costs = [], [], []
        for line in (data.get("lines") or "").splitlines():
            if not line.strip():
                continue
            reward_id, name, cost = [part.strip() for part in line.split(",", 2)]
            ids.append(as_int(reward_id, "Reward ID"))
            names.append(name)
            costs.append(as_int(cost, "Cost"))
        ok, message = capture(lambda: admin_batch_update(ids, names, costs, sender=sender))
    else:
        return jsonify({"ok": False, "message": "Unknown admin action."}), 404
    return jsonify({"ok": ok, "message": message})


@app.get("/api/history/<address>")
def api_history(address):
    target = as_address(address)
    rows = []
    zero = "0x0000000000000000000000000000000000000000"
    for block_num in range(0, w3.eth.block_number + 1):
        block = w3.eth.get_block(block_num, full_transactions=True)
        for tx in block.transactions:
            if not tx["to"]:
                continue
            if tx["to"].lower() not in (CORE_ADDRESS.lower(), COIN_ADDRESS.lower()):
                continue
            receipt = w3.eth.get_transaction_receipt(tx.hash)
            for event in core.events.UserRegistered().process_receipt(receipt, errors=DISCARD):
                if event["args"]["user"].lower() == target.lower():
                    rows.append({"block": block_num, "action": "Registered", "rpc": "-", "eth": "0"})
            for event in core.events.RewardPurchased().process_receipt(receipt, errors=DISCARD):
                if event["args"]["user"].lower() == target.lower():
                    rows.append({"block": block_num, "action": "Bought reward", "rpc": f"-{event['args']['cost']}", "eth": "0"})
            for event in coin.events.Transfer().process_receipt(receipt, errors=DISCARD):
                from_addr = event["args"]["from"]
                to_addr = event["args"]["to"]
                amount = event["args"]["amount"]
                if to_addr.lower() == target.lower():
                    action = "Minted coins" if from_addr.lower() == zero else "Received coins"
                    rows.append({"block": block_num, "action": action, "rpc": f"+{amount}", "eth": "0"})
                elif from_addr.lower() == target.lower():
                    rows.append({"block": block_num, "action": "Sent coins", "rpc": f"-{amount}", "eth": "0"})
    return jsonify({"history": rows})


@app.get("/api/snapshot.csv")
def api_snapshot():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Account Address", "Reward Point Coin Balance", "ETH Balance"])
    for account in w3.eth.accounts:
        writer.writerow([account, coin.functions.balanceOf(account).call(), float(w3.from_wei(w3.eth.get_balance(account), "ether"))])
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=balance_snapshot.csv"})


PAGE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Store Rewards Web GUI</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; font-family: Segoe UI, Arial, sans-serif; background: #f5f7f3; color: #17202a; }
    header { padding: 16px 22px; background: #fff; border-bottom: 1px solid #d9dfd6; display: flex; justify-content: space-between; gap: 12px; align-items: center; position: sticky; top: 0; }
    h1 { margin: 0; font-size: 22px; }
    main { display: grid; grid-template-columns: 230px 1fr; min-height: calc(100vh - 64px); }
    nav { padding: 14px; background: #fff; border-right: 1px solid #d9dfd6; }
    nav button { width: 100%; text-align: left; margin-bottom: 8px; background: transparent; border: 1px solid transparent; }
    nav button.active { background: #e8f2ec; border-color: #c5d9cd; color: #176149; }
    .content { padding: 18px; }
    .tab { display: none; }
    .tab.active { display: block; }
    .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-bottom: 14px; }
    section { background: #fff; border: 1px solid #d9dfd6; border-radius: 8px; padding: 14px; box-shadow: 0 12px 30px rgba(22, 32, 27, .08); }
    h2 { margin: 0 0 12px; font-size: 16px; }
    label { display: block; margin: 9px 0 4px; color: #647064; font-size: 12px; font-weight: 700; }
    input, select, textarea { width: 100%; padding: 9px; border: 1px solid #d9dfd6; border-radius: 6px; font: inherit; }
    textarea { min-height: 90px; font-family: Consolas, monospace; }
    button { border: 1px solid #d9dfd6; border-radius: 6px; padding: 9px 11px; font-weight: 700; cursor: pointer; background: #fff; }
    button.primary { background: #1f7a5c; color: white; border-color: #1f7a5c; }
    .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
    table { width: 100%; border-collapse: collapse; }
    th, td { padding: 8px; border-bottom: 1px solid #e3e8e0; text-align: left; vertical-align: top; }
    th { color: #647064; font-size: 12px; text-transform: uppercase; }
    .mono { font-family: Consolas, monospace; overflow-wrap: anywhere; }
    .output { min-height: 130px; max-height: 260px; overflow: auto; white-space: pre-wrap; background: #17202a; color: #eef7ef; border-radius: 8px; padding: 12px; font-family: Consolas, monospace; }
    .chip { border: 1px solid #d9dfd6; border-radius: 999px; padding: 6px 10px; background: #eef4ed; font-size: 13px; }
    @media (max-width: 850px) { main, .grid { grid-template-columns: 1fr; } nav { border-right: 0; border-bottom: 1px solid #d9dfd6; } }
  </style>
</head>
<body>
  <header>
    <h1>Store Rewards & Points</h1>
    <div><span class="chip" id="blockChip">Loading</span> <span class="chip" id="pausedChip">Status</span></div>
  </header>
  <main>
    <nav>
      <button class="active" data-tab="user">User</button>
      <button data-tab="admin">Admin</button>
      <button data-tab="system">System</button>
      <button data-tab="history">History</button>
    </nav>
    <div class="content">
      <div class="tab active" id="user">
        <div class="grid">
          <section><h2>User Wallet</h2><label>Account</label><select id="account"></select><label>Name</label><input id="name" value="Web User"><div class="actions"><button class="primary" onclick="registerUser()">Register</button><button onclick="loadState()">Refresh</button></div></section>
          <section><h2>Transfer RPC</h2><label>To</label><select id="to"></select><label>Amount</label><input id="amount" type="number" value="5"><div class="actions"><button class="primary" onclick="transferCoins()">Send</button></div></section>
        </div>
        <section><h2>Rewards</h2><table><thead><tr><th>ID</th><th>Name</th><th>Cost</th><th></th></tr></thead><tbody id="rewards"></tbody></table></section>
        <section style="margin-top:14px"><h2>Output</h2><div class="output" id="output">Ready.</div></section>
      </div>
      <div class="tab" id="admin">
        <div class="grid">
          <section><h2>Admin</h2><label>Password</label><input id="password" type="password" value="crypto2024"><label>Mint To</label><select id="mintTo"></select><label>Amount</label><input id="mintAmount" type="number" value="25"><div class="actions"><button class="primary" onclick="adminPost('mint',{to:v('mintTo'),amount:v('mintAmount')})">Mint</button><button onclick="adminPost('pause',{})">Pause</button><button onclick="adminPost('resume',{})">Resume</button></div></section>
          <section><h2>Add / Update Reward</h2><label>Name</label><input id="rewardName" value="Web Reward"><label>Cost</label><input id="rewardCost" type="number" value="20"><div class="actions"><button class="primary" onclick="adminPost('add',{name:v('rewardName'),cost:v('rewardCost')})">Add</button></div><label>ID</label><input id="rewardId" type="number" value="1"><div class="actions"><button onclick="adminPost('update',{rewardId:v('rewardId'),name:v('rewardName'),cost:v('rewardCost')})">Update</button></div></section>
        </div>
        <div class="grid">
          <section><h2>Batch Add</h2><textarea id="batchAdd">Tea,12
Coupon,30</textarea><div class="actions"><button onclick="adminPost('batch-add',{lines:v('batchAdd')})">Batch Add</button></div></section>
          <section><h2>Batch Update / Owner</h2><textarea id="batchUpdate">1,Free Coffee Updated,11</textarea><label>New Admin</label><select id="newOwner"></select><div class="actions"><button onclick="adminPost('batch-update',{lines:v('batchUpdate')})">Batch Update</button><button onclick="adminPost('owner',{to:v('newOwner')})">Transfer Ownership</button></div></section>
        </div>
      </div>
      <div class="tab" id="system">
        <section><h2>System</h2><div id="systemInfo" class="mono"></div><div class="actions"><button onclick="loadState()">Refresh</button><button onclick="location.href='/api/snapshot.csv'">Download CSV</button></div></section>
        <section style="margin-top:14px"><h2>Accounts</h2><table><thead><tr><th>#</th><th>Address</th><th>Name</th><th>RPC</th><th>ETH</th></tr></thead><tbody id="accounts"></tbody></table></section>
      </div>
      <div class="tab" id="history">
        <section><h2>History</h2><label>Account</label><select id="historyAccount"></select><div class="actions"><button class="primary" onclick="loadHistory()">Load</button></div></section>
        <section style="margin-top:14px"><table><thead><tr><th>Block</th><th>Action</th><th>RPC</th><th>ETH</th></tr></thead><tbody id="historyRows"></tbody></table></section>
      </div>
    </div>
  </main>
  <script>
    let state = null;
    const v = id => document.getElementById(id).value;
    const out = text => document.getElementById('output').textContent = text || 'Done.';
    function fill(id) {
      const el = document.getElementById(id), old = el.value;
      el.innerHTML = state.accounts.map(a => `<option value="${a.address}">Account ${a.index} - ${a.address}${a.name ? ' - ' + a.name : ''}</option>`).join('');
      if ([...el.options].some(o => o.value === old)) el.value = old;
    }
    async function loadState() {
      state = await (await fetch('/api/state')).json();
      ['account','to','mintTo','newOwner','historyAccount'].forEach(fill);
      document.getElementById('blockChip').textContent = `Block ${state.block}`;
      document.getElementById('pausedChip').textContent = state.paused ? 'Paused' : 'Running';
      document.getElementById('rewards').innerHTML = state.rewards.map(r => `<tr><td>${r.id}</td><td>${r.name}</td><td>${r.cost} RPC</td><td><button class="primary" onclick="buy(${r.id})">Buy</button></td></tr>`).join('');
      document.getElementById('accounts').innerHTML = state.accounts.map(a => `<tr><td>${a.index}</td><td class="mono">${a.address}</td><td>${a.name || '-'}</td><td>${a.rpc}</td><td>${a.eth}</td></tr>`).join('');
      document.getElementById('systemInfo').innerHTML = `Core: ${state.coreAddress}<br>Coin: ${state.coinAddress}<br>Admin: ${state.admin}<br>Rewards: ${state.rewardCount}<br>Total RPC: ${state.totalSupply}<br>Contract TXs: ${state.contractTxCount}<br>Popular: ${state.popular.map(p => p.name + ' (' + p.count + ')').join(', ') || 'No purchases yet'}`;
    }
    async function post(url, data) {
      const res = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
      const json = await res.json();
      out(json.message);
      await loadState();
    }
    const registerUser = () => post('/api/register', {account:v('account'), name:v('name')});
    const buy = id => post('/api/buy', {account:v('account'), rewardId:id});
    const transferCoins = () => post('/api/transfer', {account:v('account'), to:v('to'), amount:v('amount')});
    const adminPost = (action, data) => post('/api/admin/' + action, {...data, password:v('password')});
    async function loadHistory() {
      const json = await (await fetch('/api/history/' + v('historyAccount'))).json();
      document.getElementById('historyRows').innerHTML = json.history.map(r => `<tr><td>${r.block}</td><td>${r.action}</td><td>${r.rpc}</td><td>${r.eth}</td></tr>`).join('') || '<tr><td colspan="4">No history found.</td></tr>';
    }
    document.querySelectorAll('nav button').forEach(btn => btn.onclick = () => {
      document.querySelectorAll('nav button,.tab').forEach(el => el.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById(btn.dataset.tab).classList.add('active');
    });
    loadState();
    setInterval(loadState, 8000);
  </script>
</body>
</html>
"""


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
