import contextlib
import io
import tkinter as tk
from tkinter import messagebox, ttk

from transaction_sender import (
    admin_add_reward,
    admin_mint_coins,
    admin_pause,
    admin_resume,
    admin_update_reward,
    check_balance,
    coin,
    core,
    get_user_name,
    is_registered,
    user_buy_reward,
    user_register,
    user_transfer_coins,
    view_all_rewards,
    w3,
)


ADMIN_PASSWORD = "crypto2024"


class StoreRewardsGui(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Store Rewards & Points")
        self.geometry("1050x700")
        self.minsize(900, 560)
        self._build_style()
        self._build()
        self.refresh_all()

    def _build_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TButton", padding=(10, 6))
        style.configure("Title.TLabel", font=("Segoe UI Semibold", 18))
        style.configure("Section.TLabel", font=("Segoe UI Semibold", 11))
        style.configure("Treeview", rowheight=26)

    def _build(self):
        header = ttk.Frame(self, padding=14)
        header.pack(fill="x")
        ttk.Label(header, text="Store Rewards & Points", style="Title.TLabel").pack(side="left")
        self.status_label = ttk.Label(header, text="")
        self.status_label.pack(side="right")

        tabs = ttk.Notebook(self)
        tabs.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        self.user_tab = ttk.Frame(tabs, padding=12)
        self.admin_tab = ttk.Frame(tabs, padding=12)
        self.system_tab = ttk.Frame(tabs, padding=12)

        tabs.add(self.user_tab, text="User")
        tabs.add(self.admin_tab, text="Admin")
        tabs.add(self.system_tab, text="System")

        self._build_user_tab()
        self._build_admin_tab()
        self._build_system_tab()

    def _build_user_tab(self):
        self.user_tab.columnconfigure(0, weight=1)
        self.user_tab.columnconfigure(1, weight=2)
        self.user_tab.rowconfigure(1, weight=1)

        left = ttk.LabelFrame(self.user_tab, text="Wallet", padding=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 10))
        left.columnconfigure(1, weight=1)

        ttk.Label(left, text="Account").grid(row=0, column=0, sticky="w", pady=4)
        self.user_account = ttk.Combobox(left, state="readonly")
        self.user_account.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)
        self.user_account.bind("<<ComboboxSelected>>", lambda _event: self.refresh_user_status())

        ttk.Label(left, text="Name").grid(row=1, column=0, sticky="w", pady=4)
        self.user_name = ttk.Entry(left)
        self.user_name.insert(0, "Test User")
        self.user_name.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)

        buttons = ttk.Frame(left)
        buttons.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(buttons, text="Register", command=self.register_user).pack(side="left")
        ttk.Button(buttons, text="Balance", command=self.show_balance).pack(side="left", padx=6)
        ttk.Button(buttons, text="Refresh", command=self.refresh_all).pack(side="left")

        self.user_status = ttk.Label(left, text="", wraplength=330)
        self.user_status.grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))

        transfer = ttk.LabelFrame(self.user_tab, text="Transfer RPC", padding=12)
        transfer.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        transfer.columnconfigure(1, weight=1)
        ttk.Label(transfer, text="To").grid(row=0, column=0, sticky="w", pady=4)
        self.transfer_to = ttk.Combobox(transfer)
        self.transfer_to.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)
        ttk.Label(transfer, text="Amount").grid(row=1, column=0, sticky="w", pady=4)
        self.transfer_amount = ttk.Entry(transfer)
        self.transfer_amount.insert(0, "5")
        self.transfer_amount.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)
        ttk.Button(transfer, text="Send", command=self.transfer_coins).grid(row=2, column=1, sticky="e", pady=(8, 0))

        rewards = ttk.LabelFrame(self.user_tab, text="Rewards", padding=12)
        rewards.grid(row=0, column=1, rowspan=2, sticky="nsew")
        rewards.columnconfigure(0, weight=1)
        rewards.rowconfigure(0, weight=1)

        self.rewards_tree = ttk.Treeview(rewards, columns=("id", "name", "cost"), show="headings")
        self.rewards_tree.heading("id", text="ID")
        self.rewards_tree.heading("name", text="Name")
        self.rewards_tree.heading("cost", text="Cost")
        self.rewards_tree.column("id", width=70, anchor="center")
        self.rewards_tree.column("cost", width=90, anchor="center")
        self.rewards_tree.grid(row=0, column=0, sticky="nsew")
        self.rewards_tree.bind("<<TreeviewSelect>>", self._select_reward)

        reward_actions = ttk.Frame(rewards)
        reward_actions.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(reward_actions, text="Reward ID").pack(side="left")
        self.reward_id = ttk.Entry(reward_actions, width=8)
        self.reward_id.insert(0, "1")
        self.reward_id.pack(side="left", padx=8)
        ttk.Button(reward_actions, text="Buy", command=self.buy_reward).pack(side="left")

        self.output = tk.Text(rewards, height=10, wrap="word", bg="#111827", fg="#e5e7eb", font=("Consolas", 9))
        self.output.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        rewards.rowconfigure(2, weight=1)

    def _build_admin_tab(self):
        self.admin_tab.columnconfigure(0, weight=1)
        self.admin_tab.columnconfigure(1, weight=1)

        login = ttk.LabelFrame(self.admin_tab, text="Admin Access", padding=12)
        login.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        login.columnconfigure(1, weight=1)
        ttk.Label(login, text="Password").grid(row=0, column=0, sticky="w")
        self.admin_password = ttk.Entry(login, show="*")
        self.admin_password.insert(0, ADMIN_PASSWORD)
        self.admin_password.grid(row=0, column=1, sticky="ew", padx=8)

        reward_box = ttk.LabelFrame(self.admin_tab, text="Rewards", padding=12)
        reward_box.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        reward_box.columnconfigure(1, weight=1)
        self.add_name = self._entry_row(reward_box, "Name", "Bonus Voucher", 0)
        self.add_cost = self._entry_row(reward_box, "Cost", "20", 1)
        ttk.Button(reward_box, text="Add Reward", command=self.add_reward).grid(row=2, column=1, sticky="e", pady=(8, 16))
        self.update_id = self._entry_row(reward_box, "ID", "1", 3)
        self.update_name = self._entry_row(reward_box, "New Name", "Updated Reward", 4)
        self.update_cost = self._entry_row(reward_box, "New Cost", "22", 5)
        ttk.Button(reward_box, text="Update Reward", command=self.update_reward).grid(row=6, column=1, sticky="e", pady=(8, 0))

        coin_box = ttk.LabelFrame(self.admin_tab, text="Coins And System", padding=12)
        coin_box.grid(row=1, column=1, sticky="nsew")
        coin_box.columnconfigure(1, weight=1)
        ttk.Label(coin_box, text="Mint To").grid(row=0, column=0, sticky="w", pady=4)
        self.mint_to = ttk.Combobox(coin_box)
        self.mint_to.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)
        self.mint_amount = self._entry_row(coin_box, "Amount", "25", 1)
        ttk.Button(coin_box, text="Mint", command=self.mint_coins).grid(row=2, column=1, sticky="e", pady=(8, 16))
        ttk.Button(coin_box, text="Pause", command=self.pause_contract).grid(row=3, column=0, sticky="ew", pady=4)
        ttk.Button(coin_box, text="Resume", command=self.resume_contract).grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=4)

        admin_out = ttk.LabelFrame(self.admin_tab, text="Admin Output", padding=12)
        admin_out.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(10, 0))
        admin_out.columnconfigure(0, weight=1)
        admin_out.rowconfigure(0, weight=1)
        self.admin_output = tk.Text(admin_out, height=12, wrap="word", bg="#111827", fg="#e5e7eb", font=("Consolas", 9))
        self.admin_output.grid(row=0, column=0, sticky="nsew")
        self.admin_tab.rowconfigure(2, weight=1)

    def _build_system_tab(self):
        self.system_tab.columnconfigure(0, weight=1)
        self.system_tab.rowconfigure(1, weight=1)
        ttk.Button(self.system_tab, text="Refresh System", command=self.refresh_system).grid(row=0, column=0, sticky="e")
        self.system_text = tk.Text(self.system_tab, wrap="word", font=("Consolas", 10))
        self.system_text.grid(row=1, column=0, sticky="nsew", pady=(10, 0))

    def _entry_row(self, parent, label, default, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=4)
        entry = ttk.Entry(parent)
        entry.insert(0, default)
        entry.grid(row=row, column=1, sticky="ew", padx=(8, 0), pady=4)
        return entry

    def _account_labels(self):
        return [f"Account {index + 1} - {account}" for index, account in enumerate(w3.eth.accounts)]

    def _address_from_label(self, label):
        return label.split(" - ", 1)[1] if " - " in label else label

    def _selected_user(self):
        return self._address_from_label(self.user_account.get())

    def _check_admin(self):
        if self.admin_password.get().strip() != ADMIN_PASSWORD:
            messagebox.showerror("Admin", "Wrong admin password.")
            return False
        return True

    def _capture(self, func, target=None):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            try:
                func()
            except Exception as exc:
                print(f"Error: {exc}")
        text = buffer.getvalue().strip() or "Done."
        self._write(target or self.output, text + "\n")
        self.refresh_all()

    def _write(self, widget, text):
        widget.insert("end", text)
        widget.see("end")

    def refresh_all(self):
        labels = self._account_labels()
        for combo in (self.user_account, self.transfer_to, self.mint_to):
            current = combo.get()
            combo["values"] = labels
            if not current and labels:
                combo.set(labels[1] if len(labels) > 1 else labels[0])
        self.refresh_rewards()
        self.refresh_user_status()
        self.refresh_system()

    def refresh_rewards(self):
        self.rewards_tree.delete(*self.rewards_tree.get_children())
        count = core.functions.rewardCount().call()
        for reward_id in range(1, count + 1):
            try:
                name, cost = core.functions.getReward(reward_id).call()
                self.rewards_tree.insert("", "end", values=(reward_id, name, cost))
            except Exception:
                pass

    def refresh_user_status(self):
        if not self.user_account.get():
            return
        address = self._selected_user()
        registered = is_registered(address)
        name = get_user_name(address) if registered else "Not registered"
        rpc = coin.functions.balanceOf(address).call()
        eth = w3.from_wei(w3.eth.get_balance(address), "ether")
        self.user_status.config(text=f"{address}\n{name} | {rpc} RPC | {eth:.4f} ETH")

    def refresh_system(self):
        admin = core.functions.getAdmin().call()
        paused = core.functions.paused().call()
        rewards = core.functions.rewardCount().call()
        supply = coin.functions.totalSupply().call()
        self.status_label.config(text=f"Block {w3.eth.block_number} | {'Paused' if paused else 'Running'}")
        lines = [
            f"Core contract : {core.address}",
            f"Coin contract : {coin.address}",
            f"Admin         : {admin}",
            f"Paused        : {paused}",
            f"Rewards       : {rewards}",
            f"Total RPC     : {supply}",
            "",
            "Accounts:",
        ]
        for index, account in enumerate(w3.eth.accounts, start=1):
            rpc = coin.functions.balanceOf(account).call()
            eth = w3.from_wei(w3.eth.get_balance(account), "ether")
            lines.append(f"{index}. {account} | {rpc} RPC | {eth:.4f} ETH")
        self.system_text.delete("1.0", "end")
        self.system_text.insert("1.0", "\n".join(lines))

    def _select_reward(self, _event=None):
        selection = self.rewards_tree.selection()
        if selection:
            reward_id = self.rewards_tree.item(selection[0], "values")[0]
            self.reward_id.delete(0, "end")
            self.reward_id.insert(0, str(reward_id))

    def register_user(self):
        self._capture(lambda: user_register(self.user_name.get().strip(), self._selected_user()))

    def show_balance(self):
        self._capture(lambda: check_balance(self._selected_user()))

    def buy_reward(self):
        self._capture(lambda: user_buy_reward(int(self.reward_id.get()), self._selected_user()))

    def transfer_coins(self):
        to_address = self._address_from_label(self.transfer_to.get())
        self._capture(lambda: user_transfer_coins(to_address, int(self.transfer_amount.get()), self._selected_user()))

    def add_reward(self):
        if self._check_admin():
            self._capture(lambda: admin_add_reward(self.add_name.get().strip(), int(self.add_cost.get()), sender=core.functions.getAdmin().call()), self.admin_output)

    def update_reward(self):
        if self._check_admin():
            self._capture(lambda: admin_update_reward(int(self.update_id.get()), self.update_name.get().strip(), int(self.update_cost.get()), sender=core.functions.getAdmin().call()), self.admin_output)

    def mint_coins(self):
        if self._check_admin():
            to_address = self._address_from_label(self.mint_to.get())
            self._capture(lambda: admin_mint_coins(to_address, int(self.mint_amount.get()), sender=core.functions.getAdmin().call()), self.admin_output)

    def pause_contract(self):
        if self._check_admin():
            self._capture(lambda: admin_pause(sender=core.functions.getAdmin().call()), self.admin_output)

    def resume_contract(self):
        if self._check_admin():
            self._capture(lambda: admin_resume(sender=core.functions.getAdmin().call()), self.admin_output)


def main():
    app = StoreRewardsGui()
    app.mainloop()


if __name__ == "__main__":
    main()
