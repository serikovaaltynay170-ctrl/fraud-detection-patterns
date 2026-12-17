from __future__ import annotations

import tkinter as tk
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from tkinter import messagebox, ttk
from typing import Dict, List, Protocol, Tuple


# --- PALETTE ---
BG_PAGE = "#F7F7FA"
BG_WHITE = "#FFFFFF"
BG_MINT = "#F1F3F8"
INK_DARK = "#111217"
INK_MUTED = "#686B78"
ACCENT_LIME = "#D8FF2B"
ACCENT_LIME_HOVER = "#C7F20C"
BORDER_SUBTLE = "#E5E6EE"
STATUS_SUCCESS_FG = "#0F7A3E"
STATUS_REVIEW_FG = "#9A5B00"
STATUS_BLOCKED_FG = "#B42318"
BAR_SAFE = "#22A06B"
BAR_WARN = "#E5A000"
BAR_DANGER = "#D92D20"


# --- DOMAIN MODELS ---
class TransactionStatus(str, Enum):
    PENDING = "Pending"
    APPROVED = "Success"
    FLAGGED = "Review"
    REJECTED = "Blocked"


@dataclass
class Account:
    account_id: str
    owner: str
    balance: float
    pin_code: str
    currency: str = "KZT"
    home_country: str = "KZ"
    recent_tx_count_1h: int = 0
    monthly_limit: float = 2_000_000.0
    spent_this_month: float = 1_380_000.0
    card_last4: str = "1234"
    is_frozen: bool = False

    def verify_pin(self, pin: str) -> bool:
        return self.pin_code == pin.strip()

    def can_debit(self, amount: float) -> bool:
        return not self.is_frozen and amount > 0 and self.balance >= amount

    def debit(self, amount: float) -> None:
        if not self.can_debit(amount):
            raise ValueError(f"Insufficient funds or frozen account {self.account_id}")
        self.balance -= amount
        self.spent_this_month += amount

    def credit(self, amount: float) -> None:
        if self.is_frozen:
            raise ValueError(f"Receiver account {self.account_id} is frozen")
        if amount <= 0:
            raise ValueError("Credit amount must be positive")
        self.balance += amount


# --- BEHAVIORAL PATTERN 1: STATE (Transaction Lifecycle) ---
class TransactionState(ABC):
    @abstractmethod
    def approve(self, tx: "Transaction") -> None:
        pass

    @abstractmethod
    def flag(self, tx: "Transaction", reason: str) -> None:
        pass

    @abstractmethod
    def reject(self, tx: "Transaction", reason: str) -> None:
        pass


class PendingState(TransactionState):
    def approve(self, tx: "Transaction") -> None:
        tx.status = TransactionStatus.APPROVED
        tx.set_state(ApprovedState())
        tx.history.append("Transfer completed")

    def flag(self, tx: "Transaction", reason: str) -> None:
        tx.status = TransactionStatus.FLAGGED
        tx.set_state(FlaggedForReviewState())
        tx.history.append(f"Held for verification: {reason}")

    def reject(self, tx: "Transaction", reason: str) -> None:
        tx.status = TransactionStatus.REJECTED
        tx.set_state(RejectedState())
        tx.history.append(f"Transfer blocked: {reason}")


class FlaggedForReviewState(TransactionState):
    def approve(self, tx: "Transaction") -> None:
        tx.status = TransactionStatus.APPROVED
        tx.set_state(ApprovedState())
        tx.history.append("Approved after verification")

    def flag(self, tx: "Transaction", reason: str) -> None:
        tx.history.append(f"Verification note added: {reason}")

    def reject(self, tx: "Transaction", reason: str) -> None:
        tx.status = TransactionStatus.REJECTED
        tx.set_state(RejectedState())
        tx.history.append(f"Blocked after verification: {reason}")


class ApprovedState(TransactionState):
    def approve(self, tx: "Transaction") -> None:
        tx.history.append("Already completed")

    def flag(self, tx: "Transaction", reason: str) -> None:
        raise RuntimeError("Completed transfers cannot be sent to review")

    def reject(self, tx: "Transaction", reason: str) -> None:
        raise RuntimeError("Completed transfers cannot be blocked")


class RejectedState(TransactionState):
    def approve(self, tx: "Transaction") -> None:
        raise RuntimeError("Blocked transfers cannot be approved")

    def flag(self, tx: "Transaction", reason: str) -> None:
        tx.history.append(f"Alert recorded on blocked transfer: {reason}")

    def reject(self, tx: "Transaction", reason: str) -> None:
        tx.history.append("Already blocked")


@dataclass
class Transaction:
    tx_id: str
    sender_id: str
    receiver_id: str
    category: str
    amount: float
    currency: str
    ip_country: str
    device_id: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    status: TransactionStatus = TransactionStatus.PENDING
    risk_score: int = 0
    reasons: List[str] = field(default_factory=list)
    history: List[str] = field(default_factory=list)
    _state: TransactionState = field(default_factory=PendingState, repr=False)

    def set_state(self, state: TransactionState) -> None:
        self._state = state

    def approve(self) -> None:
        self._state.approve(self)

    def flag(self, reason: str) -> None:
        self.reasons.append(reason)
        self._state.flag(self, reason)

    def reject(self, reason: str) -> None:
        self.reasons.append(reason)
        self._state.reject(self, reason)


# --- CREATIONAL PATTERN: BUILDER ---
class TransactionBuilder:
    def __init__(self, tx_id: str) -> None:
        self._tx_id = tx_id
        self._sender_id: str | None = None
        self._receiver_id: str | None = None
        self._category: str = "Transfer"
        self._amount: float | None = None
        self._currency: str = "KZT"
        self._ip_country: str = "KZ"
        self._device_id: str = "web-portal"

    def from_account(self, sender_id: str) -> "TransactionBuilder":
        self._sender_id = sender_id
        return self

    def to_account(self, receiver_id: str) -> "TransactionBuilder":
        self._receiver_id = receiver_id
        return self

    def with_category(self, category: str) -> "TransactionBuilder":
        self._category = category
        return self

    def with_amount(self, amount: float, currency: str = "KZT") -> "TransactionBuilder":
        self._amount = amount
        self._currency = currency
        return self

    def from_location(self, ip_country: str, device_id: str) -> "TransactionBuilder":
        self._ip_country = ip_country
        self._device_id = device_id
        return self

    def build(self) -> Transaction:
        if not self._sender_id or not self._receiver_id:
            raise ValueError("Sender and receiver accounts are required")
        if self._sender_id == self._receiver_id:
            raise ValueError("Sender and receiver accounts must differ")
        if self._amount is None or self._amount <= 0:
            raise ValueError("Amount must be greater than zero")

        return Transaction(
            tx_id=self._tx_id,
            sender_id=self._sender_id,
            receiver_id=self._receiver_id,
            category=self._category,
            amount=self._amount,
            currency=self._currency,
            ip_country=self._ip_country,
            device_id=self._device_id,
        )


# --- CURRENCY HELPER ---
FX_TO_KZT: Dict[str, float] = {
    "KZT": 1.0,
    "USD": 500.0,
    "EUR": 540.0,
    "RUB": 5.2,
}


def convert_to_kzt(amount: float, currency: str) -> float:
    rate = FX_TO_KZT.get(currency.upper())
    if rate is None:
        raise ValueError(f"Unsupported currency: {currency}")
    return amount * rate


# --- BEHAVIORAL PATTERN 2: CHAIN OF RESPONSIBILITY (Transaction Validation) ---
class ValidationHandler(ABC):
    def __init__(self) -> None:
        self._next: ValidationHandler | None = None

    def set_next(self, handler: "ValidationHandler") -> "ValidationHandler":
        self._next = handler
        return handler

    def handle(self, tx: Transaction, sender: Account, receiver: Account) -> str | None:
        error = self._validate(tx, sender, receiver)
        if error:
            return error
        if self._next:
            return self._next.handle(tx, sender, receiver)
        return None

    @abstractmethod
    def _validate(self, tx: Transaction, sender: Account, receiver: Account) -> str | None:
        pass


class AccountStatusValidator(ValidationHandler):
    def _validate(self, tx: Transaction, sender: Account, receiver: Account) -> str | None:
        if sender.is_frozen:
            return f"Sender account {sender.account_id} is frozen"
        if receiver.is_frozen:
            return f"Receiver account {receiver.account_id} is frozen"
        return None


class SufficientFundsValidator(ValidationHandler):
    def _validate(self, tx: Transaction, sender: Account, receiver: Account) -> str | None:
        amount_kzt = convert_to_kzt(tx.amount, tx.currency)
        if not sender.can_debit(amount_kzt):
            return f"Insufficient funds on {sender.account_id} (need {amount_kzt:,.0f} KZT)"
        return None


# --- BEHAVIORAL PATTERN 3: STRATEGY (Fraud Detection Rules) ---
class FraudRuleStrategy(ABC):
    @abstractmethod
    def evaluate(self, tx: Transaction, sender: Account) -> Tuple[int, str | None]:
        pass


class HighAmountRule(FraudRuleStrategy):
    def __init__(self, threshold_kzt: float = 500_000.0, points: int = 35) -> None:
        self.threshold_kzt = threshold_kzt
        self.points = points

    def evaluate(self, tx: Transaction, sender: Account) -> Tuple[int, str | None]:
        amount_kzt = convert_to_kzt(tx.amount, tx.currency)
        if amount_kzt >= self.threshold_kzt:
            return (
                self.points,
                f"High amount (~{amount_kzt:,.0f} KZT >= {self.threshold_kzt:,.0f} KZT)",
            )
        return 0, None


class ForeignIpRule(FraudRuleStrategy):
    def __init__(self, points: int = 30) -> None:
        self.points = points

    def evaluate(self, tx: Transaction, sender: Account) -> Tuple[int, str | None]:
        if tx.ip_country.strip().upper() != sender.home_country.strip().upper():
            return (
                self.points,
                f"Foreign IP ({tx.ip_country.upper()} vs {sender.home_country.upper()})",
            )
        return 0, None


class VelocityRule(FraudRuleStrategy):
    def __init__(self, max_tx_1h: int = 5, points: int = 25) -> None:
        self.max_tx_1h = max_tx_1h
        self.points = points

    def evaluate(self, tx: Transaction, sender: Account) -> Tuple[int, str | None]:
        if sender.recent_tx_count_1h >= self.max_tx_1h:
            return (
                self.points,
                f"Velocity spike ({sender.recent_tx_count_1h} tx in last hour)",
            )
        return 0, None


class MonthlyLimitRule(FraudRuleStrategy):
    def __init__(self, points: int = 40) -> None:
        self.points = points

    def evaluate(self, tx: Transaction, sender: Account) -> Tuple[int, str | None]:
        amount_kzt = convert_to_kzt(tx.amount, tx.currency)
        if sender.spent_this_month + amount_kzt > sender.monthly_limit:
            return (
                self.points,
                f"Monthly limit exceeded ({sender.spent_this_month + amount_kzt:,.0f} > {sender.monthly_limit:,.0f} KZT)",
            )
        return 0, None


class FraudEngine:
    def __init__(
        self,
        rules: List[FraudRuleStrategy],
        review_threshold: int = 35,
        block_threshold: int = 70,
    ) -> None:
        self.rules = rules
        self.review_threshold = review_threshold
        self.block_threshold = block_threshold

    def assess(self, tx: Transaction, sender: Account) -> None:
        total_score = 0
        triggered_reasons: List[str] = []

        for rule in self.rules:
            points, reason = rule.evaluate(tx, sender)
            total_score += points
            if reason:
                triggered_reasons.append(reason)

        tx.risk_score = total_score

        if total_score >= self.block_threshold:
            summary = "; ".join(triggered_reasons) if triggered_reasons else "High risk score"
            tx.reject(summary)
        elif total_score >= self.review_threshold:
            summary = "; ".join(triggered_reasons) if triggered_reasons else "Suspicious activity"
            tx.flag(summary)
        else:
            tx.approve()


# --- BEHAVIORAL PATTERN 4: OBSERVER (Real-Time Notifications) ---
class NotificationObserver(ABC):
    @abstractmethod
    def update(self, tx: Transaction, event_message: str) -> None:
        pass


class RealTimeFeedObserver(NotificationObserver):
    def __init__(self) -> None:
        self.feed: List[str] = []

    def update(self, tx: Transaction, event_message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        tag = tx.status.value.upper()
        self.feed.insert(0, f"[{stamp}] [{tag}] {tx.tx_id}: {event_message}")


# --- STRUCTURAL PATTERN: PROXY (Authentication & Access Control) ---
class TransferProcessor(Protocol):
    accounts: Dict[str, Account]
    engine: FraudEngine
    transactions: List[Transaction]
    notifications: List[str]

    def get_transaction(self, tx_id: str) -> Transaction: ...

    def toggle_account_freeze(self, account_id: str) -> Account: ...

    def process_transfer(
        self,
        sender_id: str,
        receiver_id: str,
        amount: float,
        currency: str,
        category: str,
        ip_country: str,
        device_id: str,
        pin_code: str = "",
    ) -> Transaction: ...

    def manual_approve_flagged(self, tx_id: str) -> Transaction: ...

    def manual_reject_flagged(self, tx_id: str, reason: str = "Rejected by analyst") -> Transaction: ...


class TransferService:
    def __init__(
        self,
        accounts: Dict[str, Account],
        engine: FraudEngine,
        validator_chain: ValidationHandler,
    ) -> None:
        self.accounts = accounts
        self.engine = engine
        self.validator_chain = validator_chain
        self.transactions: List[Transaction] = []
        self._observers: List[NotificationObserver] = []
        self._feed_observer = RealTimeFeedObserver()
        self.attach(self._feed_observer)
        self._counter = 1

    @property
    def notifications(self) -> List[str]:
        return self._feed_observer.feed

    def attach(self, observer: NotificationObserver) -> None:
        self._observers.append(observer)

    def _notify(self, tx: Transaction, message: str) -> None:
        for observer in self._observers:
            observer.update(tx, message)

    def next_tx_id(self) -> str:
        tx_id = f"TX-{self._counter:04d}"
        self._counter += 1
        return tx_id

    def get_transaction(self, tx_id: str) -> Transaction:
        for tx in self.transactions:
            if tx.tx_id == tx_id:
                return tx
        raise KeyError(f"Transaction {tx_id} not found")

    def toggle_account_freeze(self, account_id: str) -> Account:
        if account_id not in self.accounts:
            raise ValueError(f"Account {account_id} not found")
        acc = self.accounts[account_id]
        acc.is_frozen = not acc.is_frozen
        return acc

    def process_transfer(
        self,
        sender_id: str,
        receiver_id: str,
        amount: float,
        currency: str,
        category: str,
        ip_country: str,
        device_id: str,
        pin_code: str = "",
    ) -> Transaction:
        if sender_id not in self.accounts or receiver_id not in self.accounts:
            raise ValueError("Unknown sender or receiver account")

        sender = self.accounts[sender_id]
        receiver = self.accounts[receiver_id]

        tx = (
            TransactionBuilder(self.next_tx_id())
            .from_account(sender_id)
            .to_account(receiver_id)
            .with_category(category)
            .with_amount(amount, currency)
            .from_location(ip_country, device_id)
            .build()
        )

        validation_error = self.validator_chain.handle(tx, sender, receiver)
        if validation_error:
            tx.reject(validation_error)
            self.transactions.append(tx)
            self._notify(tx, f"Validation failed — {validation_error}")
            return tx

        self.engine.assess(tx, sender)
        amount_kzt = convert_to_kzt(amount, currency)

        if tx.status == TransactionStatus.APPROVED:
            sender.debit(amount_kzt)
            receiver.credit(amount_kzt)
            sender.recent_tx_count_1h += 1
            self._notify(tx, f"Push sent: {amount:,.0f} {currency} transferred to {receiver.owner}")
        elif tx.status == TransactionStatus.FLAGGED:
            tx.history.append("Funds reserved in review queue")
            self._notify(tx, f"SMS/2FA Alert: transfer held for review (Risk {tx.risk_score})")
        elif tx.status == TransactionStatus.REJECTED:
            self._notify(tx, f"Security Block: fraud threshold exceeded (Risk {tx.risk_score})")

        self.transactions.append(tx)
        return tx

    def manual_approve_flagged(self, tx_id: str) -> Transaction:
        tx = self.get_transaction(tx_id)
        if tx.status != TransactionStatus.FLAGGED:
            raise ValueError("Only transactions in Review status can be manually approved")

        sender = self.accounts[tx.sender_id]
        receiver = self.accounts[tx.receiver_id]
        amount_kzt = convert_to_kzt(tx.amount, tx.currency)

        sender.debit(amount_kzt)
        receiver.credit(amount_kzt)
        sender.recent_tx_count_1h += 1
        tx.approve()
        self._notify(tx, f"Manual review passed — {tx.amount:,.0f} {tx.currency} credited")
        return tx

    def manual_reject_flagged(self, tx_id: str, reason: str = "Rejected by analyst") -> Transaction:
        tx = self.get_transaction(tx_id)
        if tx.status != TransactionStatus.FLAGGED:
            raise ValueError("Only transactions in Review status can be blocked")
        tx.reject(reason)
        self._notify(tx, f"Manual block applied — {reason}")
        return tx


class SecureTransferProxy:
    """Structural Proxy: enforces PIN authentication before delegating to TransferService."""

    def __init__(self, real_service: TransferService) -> None:
        self._real_service = real_service

    @property
    def accounts(self) -> Dict[str, Account]:
        return self._real_service.accounts

    @property
    def engine(self) -> FraudEngine:
        return self._real_service.engine

    @property
    def transactions(self) -> List[Transaction]:
        return self._real_service.transactions

    @property
    def notifications(self) -> List[str]:
        return self._real_service.notifications

    def get_transaction(self, tx_id: str) -> Transaction:
        return self._real_service.get_transaction(tx_id)

    def toggle_account_freeze(self, account_id: str) -> Account:
        return self._real_service.toggle_account_freeze(account_id)

    def process_transfer(
        self,
        sender_id: str,
        receiver_id: str,
        amount: float,
        currency: str,
        category: str,
        ip_country: str,
        device_id: str,
        pin_code: str = "",
    ) -> Transaction:
        if sender_id not in self._real_service.accounts:
            raise ValueError("Unknown sender account")
        sender = self._real_service.accounts[sender_id]
        if not sender.verify_pin(pin_code):
            raise PermissionError(f"Authentication failed: invalid PIN for {sender_id}")

        return self._real_service.process_transfer(
            sender_id=sender_id,
            receiver_id=receiver_id,
            amount=amount,
            currency=currency,
            category=category,
            ip_country=ip_country,
            device_id=device_id,
            pin_code=pin_code,
        )

    def manual_approve_flagged(self, tx_id: str) -> Transaction:
        return self._real_service.manual_approve_flagged(tx_id)

    def manual_reject_flagged(self, tx_id: str, reason: str = "Rejected by analyst") -> Transaction:
        return self._real_service.manual_reject_flagged(tx_id, reason)


# --- UI (TKINTER) ---
class FraudApp(tk.Tk):
    def __init__(self, service: TransferProcessor) -> None:
        super().__init__()
        self.service = service
        self.title("Square Card • Anti-Fraud Transfer Monitor")
        self.geometry("1220x800")
        self.minsize(1040, 680)
        self.configure(bg=BG_PAGE)

        self._setup_styles()
        self._build_ui()
        self._on_sender_changed()
        self._refresh_accounts_panel()
        self._refresh_transactions_table()

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure("Card.TFrame", background=BG_WHITE, relief="flat")
        style.configure("Page.TFrame", background=BG_PAGE)
        style.configure("Header.TLabel", background=BG_PAGE, foreground=INK_DARK, font=("Segoe UI", 18, "bold"))
        style.configure("Sub.TLabel", background=BG_PAGE, foreground=INK_MUTED, font=("Segoe UI", 10))
        style.configure("CardTitle.TLabel", background=BG_WHITE, foreground=INK_DARK, font=("Segoe UI", 12, "bold"))
        style.configure("FieldLabel.TLabel", background=BG_WHITE, foreground=INK_MUTED, font=("Segoe UI", 8, "bold"))

        style.configure("TEntry", padding=(8, 6), fieldbackground=BG_MINT, bordercolor=BORDER_SUBTLE)
        style.configure("TCombobox", padding=(6, 5), fieldbackground=BG_MINT, bordercolor=BORDER_SUBTLE)

        style.configure(
            "Lime.TButton",
            background=ACCENT_LIME,
            foreground=INK_DARK,
            font=("Segoe UI", 10, "bold"),
            padding=(12, 9),
            borderwidth=0,
        )
        style.map("Lime.TButton", background=[("active", ACCENT_LIME_HOVER)])

        style.configure(
            "Secondary.TButton",
            background=BG_MINT,
            foreground=INK_DARK,
            font=("Segoe UI", 9, "bold"),
            padding=(10, 6),
            borderwidth=0,
        )
        style.map("Secondary.TButton", background=[("active", BORDER_SUBTLE)])

        style.configure(
            "Treeview",
            background=BG_WHITE,
            foreground=INK_DARK,
            fieldbackground=BG_WHITE,
            rowheight=30,
            font=("Segoe UI", 9),
            bordercolor=BORDER_SUBTLE,
        )
        style.configure(
            "Treeview.Heading",
            background=BG_MINT,
            foreground=INK_DARK,
            font=("Segoe UI", 9, "bold"),
            padding=(6, 6),
        )

    def _build_ui(self) -> None:
        top = ttk.Frame(self, style="Page.TFrame", padding=(24, 18, 24, 8))
        top.pack(fill="x")
        ttk.Label(top, text="Transfer Risk & State Monitor", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            top,
            text="Authenticated transfers, validation pipeline, real-time fraud scoring & live alerts",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        main = ttk.Frame(self, style="Page.TFrame", padding=(24, 8, 24, 24))
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=5)
        main.columnconfigure(1, weight=7)
        main.rowconfigure(0, weight=1)

        left = ttk.Frame(main, style="Page.TFrame")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        self._build_transfer_form(left)
        self._build_accounts_box(left)

        right = ttk.Frame(main, style="Page.TFrame")
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=3)
        right.rowconfigure(1, weight=2)
        right.columnconfigure(0, weight=1)

        self._build_transactions_box(right)
        self._build_details_box(right)

    def _build_transfer_form(self, parent: ttk.Frame) -> None:
        card = ttk.Frame(parent, style="Card.TFrame", padding=18)
        card.pack(fill="x", pady=(0, 14))

        ttk.Label(card, text="New Authenticated Transfer", style="CardTitle.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )

        account_ids = list(self.service.accounts.keys())

        ttk.Label(card, text="SENDER", style="FieldLabel.TLabel").grid(row=1, column=0, sticky="w")
        self.sender_var = tk.StringVar(value=account_ids[0])
        sender_cb = ttk.Combobox(card, textvariable=self.sender_var, values=account_ids, state="readonly")
        sender_cb.grid(row=2, column=0, sticky="ew", padx=(0, 8), pady=(3, 10))
        sender_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_sender_changed())

        ttk.Label(card, text="RECEIVER", style="FieldLabel.TLabel").grid(row=1, column=1, sticky="w")
        self.receiver_var = tk.StringVar(value=account_ids[1] if len(account_ids) > 1 else account_ids[0])
        ttk.Combobox(card, textvariable=self.receiver_var, values=account_ids, state="readonly").grid(
            row=2, column=1, sticky="ew", padx=(8, 0), pady=(3, 10)
        )

        ttk.Label(card, text="AMOUNT", style="FieldLabel.TLabel").grid(row=3, column=0, sticky="w")
        self.amount_var = tk.StringVar(value="150000")
        ttk.Entry(card, textvariable=self.amount_var).grid(row=4, column=0, sticky="ew", padx=(0, 8), pady=(3, 10))

        ttk.Label(card, text="CURRENCY", style="FieldLabel.TLabel").grid(row=3, column=1, sticky="w")
        self.currency_var = tk.StringVar(value="KZT")
        ttk.Combobox(card, textvariable=self.currency_var, values=list(FX_TO_KZT.keys()), state="readonly").grid(
            row=4, column=1, sticky="ew", padx=(8, 0), pady=(3, 10)
        )

        ttk.Label(card, text="IP COUNTRY", style="FieldLabel.TLabel").grid(row=5, column=0, sticky="w")
        self.country_var = tk.StringVar(value="KZ")
        ttk.Combobox(card, textvariable=self.country_var, values=["KZ", "US", "DE", "RU", "GB"], state="readonly").grid(
            row=6, column=0, sticky="ew", padx=(0, 8), pady=(3, 10)
        )

        ttk.Label(card, text="CATEGORY", style="FieldLabel.TLabel").grid(row=5, column=1, sticky="w")
        self.category_var = tk.StringVar(value="P2P Transfer")
        ttk.Entry(card, textvariable=self.category_var).grid(row=6, column=1, sticky="ew", padx=(8, 0), pady=(3, 10))

        ttk.Label(card, text="DEVICE ID", style="FieldLabel.TLabel").grid(row=7, column=0, sticky="w")
        self.device_var = tk.StringVar(value="ios-app-v4")
        ttk.Entry(card, textvariable=self.device_var).grid(row=8, column=0, sticky="ew", padx=(0, 8), pady=(3, 14))

        ttk.Label(card, text="AUTH PIN (Proxy Check)", style="FieldLabel.TLabel").grid(row=7, column=1, sticky="w")
        self.pin_var = tk.StringVar(value="1111")
        ttk.Entry(card, textvariable=self.pin_var, show="•").grid(row=8, column=1, sticky="ew", padx=(8, 0), pady=(3, 14))

        card.columnconfigure(0, weight=1)
        card.columnconfigure(1, weight=1)

        ttk.Button(card, text="Authenticate, Validate & Send", style="Lime.TButton", command=self._on_send_transfer).grid(
            row=9, column=0, columnspan=2, sticky="ew"
        )

    def _build_accounts_box(self, parent: ttk.Frame) -> None:
        card = ttk.Frame(parent, style="Card.TFrame", padding=18)
        card.pack(fill="both", expand=True)

        header = ttk.Frame(card, style="Card.TFrame")
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="Accounts & Monthly Limits", style="CardTitle.TLabel").pack(side="left")

        ttk.Button(
            header,
            text="Freeze / Unfreeze Sender",
            style="Secondary.TButton",
            command=self._on_toggle_freeze,
        ).pack(side="right")

        self.limits_canvas = tk.Canvas(
            card,
            height=175,
            bg=BG_MINT,
            highlightthickness=0,
            bd=0,
        )
        self.limits_canvas.pack(fill="both", expand=True)
        self.limits_canvas.bind("<Configure>", lambda _e: self._draw_account_limits())

    def _build_transactions_box(self, parent: ttk.Frame) -> None:
        card = ttk.Frame(parent, style="Card.TFrame", padding=18)
        card.grid(row=0, column=0, sticky="nsew", pady=(0, 14))
        card.rowconfigure(1, weight=1)
        card.columnconfigure(0, weight=1)

        header = ttk.Frame(card, style="Card.TFrame")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(header, text="Transactions", style="CardTitle.TLabel").pack(side="left")

        ttk.Button(header, text="Approve Review", style="Lime.TButton", command=self._on_approve_selected).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(header, text="Block Review", style="Secondary.TButton", command=self._on_reject_selected).pack(
            side="right"
        )

        table_wrap = ttk.Frame(card, style="Card.TFrame")
        table_wrap.grid(row=1, column=0, sticky="nsew")
        table_wrap.rowconfigure(0, weight=1)
        table_wrap.columnconfigure(0, weight=1)

        columns = ("id", "from", "to", "amount", "ip", "score", "status")
        self.tree = ttk.Treeview(table_wrap, columns=columns, show="headings", selectmode="browse")
        headings = {
            "id": ("ID", 78, "w"),
            "from": ("From", 88, "w"),
            "to": ("To", 88, "w"),
            "amount": ("Amount", 130, "e"),
            "ip": ("IP", 54, "center"),
            "score": ("Risk", 58, "center"),
            "status": ("Status", 92, "center"),
        }
        for col, (title, width, anchor) in headings.items():
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=50, anchor=anchor)

        self.tree.tag_configure("status_success", foreground=STATUS_SUCCESS_FG)
        self.tree.tag_configure("status_review", foreground=STATUS_REVIEW_FG)
        self.tree.tag_configure("status_blocked", foreground=STATUS_BLOCKED_FG)

        x_scroll = ttk.Scrollbar(table_wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(xscrollcommand=x_scroll.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        x_scroll.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._refresh_details())

    def _build_details_box(self, parent: ttk.Frame) -> None:
        card = ttk.Frame(parent, style="Card.TFrame", padding=18)
        card.grid(row=1, column=0, sticky="nsew")
        card.rowconfigure(2, weight=1)
        card.columnconfigure(0, weight=1)

        ttk.Label(card, text="Risk Meter, Audit History & Real-Time Notifications", style="CardTitle.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 8)
        )

        self.risk_canvas = tk.Canvas(
            card,
            height=42,
            bg=BG_MINT,
            highlightthickness=0,
            bd=0,
        )
        self.risk_canvas.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.risk_canvas.bind("<Configure>", lambda _e: self._refresh_details())

        self.details_text = tk.Text(
            card,
            height=7,
            bg=BG_MINT,
            fg=INK_DARK,
            relief="flat",
            padx=10,
            pady=8,
            font=("Consolas", 9),
            state="disabled",
            wrap="word",
        )
        self.details_text.grid(row=2, column=0, sticky="nsew")

    def _on_sender_changed(self) -> None:
        sender_id = self.sender_var.get()
        if sender_id in self.service.accounts:
            self.pin_var.set(self.service.accounts[sender_id].pin_code)

    def _on_toggle_freeze(self) -> None:
        sender_id = self.sender_var.get()
        acc = self.service.toggle_account_freeze(sender_id)
        self._refresh_accounts_panel()
        state_label = "FROZEN" if acc.is_frozen else "ACTIVE"
        messagebox.showinfo("Account Status Updated", f"Account {acc.account_id} is now {state_label}.")

    def _draw_account_limits(self) -> None:
        c = self.limits_canvas
        c.delete("all")
        width = max(c.winfo_width(), 260)
        pad_x = 12
        y = 10
        row_step = 58

        for acc in self.service.accounts.values():
            ratio = (acc.spent_this_month / acc.monthly_limit) if acc.monthly_limit > 0 else 0.0
            clamped = min(max(ratio, 0.0), 1.0)
            bar_w = width - pad_x * 2
            fill_w = int(bar_w * clamped)

            if acc.is_frozen:
                bar_color = BAR_DANGER
            elif ratio >= 0.9:
                bar_color = BAR_DANGER
            elif ratio >= 0.7:
                bar_color = BAR_WARN
            else:
                bar_color = BAR_SAFE

            status_suffix = " [FROZEN]" if acc.is_frozen else ""
            c.create_text(
                pad_x,
                y,
                anchor="nw",
                text=f"{acc.account_id} ({acc.owner}) [*{acc.card_last4}]{status_suffix}  •  {acc.balance:,.0f} KZT",
                fill=BAR_DANGER if acc.is_frozen else INK_DARK,
                font=("Segoe UI", 9, "bold"),
            )
            c.create_text(
                width - pad_x,
                y,
                anchor="ne",
                text=f"{ratio * 100:.0f}% limit",
                fill=INK_MUTED,
                font=("Segoe UI", 8, "bold"),
            )

            bar_y = y + 20
            c.create_rectangle(pad_x, bar_y, pad_x + bar_w, bar_y + 10, fill=BORDER_SUBTLE, outline="")
            if fill_w > 0:
                c.create_rectangle(pad_x, bar_y, pad_x + fill_w, bar_y + 10, fill=bar_color, outline="")

            c.create_text(
                pad_x,
                bar_y + 13,
                anchor="nw",
                text=f"Spent: {acc.spent_this_month:,.0f} / {acc.monthly_limit:,.0f} KZT  |  1h Tx: {acc.recent_tx_count_1h}  |  PIN: {acc.pin_code}",
                fill=INK_MUTED,
                font=("Consolas", 8),
            )
            y += row_step

    def _draw_risk_meter(self, score: int) -> None:
        c = self.risk_canvas
        c.delete("all")
        width = max(c.winfo_width(), 300)
        max_scale = 100.0
        review_t = self.service.engine.review_threshold
        block_t = self.service.engine.block_threshold

        pad_x = 12
        track_w = width - pad_x * 2
        track_y = 18
        track_h = 10

        x_review = pad_x + int(track_w * min(review_t, max_scale) / max_scale)
        x_block = pad_x + int(track_w * min(block_t, max_scale) / max_scale)
        x_end = pad_x + track_w

        c.create_rectangle(pad_x, track_y, x_review, track_y + track_h, fill=BAR_SAFE, outline="")
        c.create_rectangle(x_review, track_y, x_block, track_y + track_h, fill=BAR_WARN, outline="")
        c.create_rectangle(x_block, track_y, x_end, track_y + track_h, fill=BAR_DANGER, outline="")

        c.create_text(pad_x, 5, anchor="nw", text=f"Risk Score: {score}", fill=INK_DARK, font=("Segoe UI", 9, "bold"))
        c.create_text(x_review, 5, anchor="n", text=f"Review ({review_t})", fill=INK_MUTED, font=("Segoe UI", 8))
        c.create_text(x_block, 5, anchor="n", text=f"Block ({block_t})", fill=INK_MUTED, font=("Segoe UI", 8))

        marker_x = pad_x + int(track_w * min(max(score, 0), max_scale) / max_scale)
        c.create_oval(
            marker_x - 6,
            track_y - 2,
            marker_x + 6,
            track_y + track_h + 2,
            fill=INK_DARK,
            outline=BG_WHITE,
            width=2,
        )

    def _on_send_transfer(self) -> None:
        try:
            amount = float(self.amount_var.get().replace(",", ".").strip())
            tx = self.service.process_transfer(
                sender_id=self.sender_var.get(),
                receiver_id=self.receiver_var.get(),
                amount=amount,
                currency=self.currency_var.get(),
                category=self.category_var.get().strip() or "Transfer",
                ip_country=self.country_var.get(),
                device_id=self.device_var.get().strip() or "unknown-device",
                pin_code=self.pin_var.get(),
            )
        except PermissionError as auth_exc:
            messagebox.showerror("Authentication Error (Proxy)", str(auth_exc))
            return
        except Exception as exc:
            messagebox.showerror("Transfer Error", str(exc))
            return

        self._refresh_accounts_panel()
        self._refresh_transactions_table(select_tx_id=tx.tx_id)

    def _selected_tx_id(self) -> str | None:
        selected = self.tree.selection()
        if not selected:
            return None
        values = self.tree.item(selected[0], "values")
        return values[0] if values else None

    def _on_approve_selected(self) -> None:
        tx_id = self._selected_tx_id()
        if not tx_id:
            messagebox.showinfo("Selection required", "Select a transaction in Review status.")
            return
        try:
            self.service.manual_approve_flagged(tx_id)
        except Exception as exc:
            messagebox.showwarning("Action not allowed", str(exc))
            return
        self._refresh_accounts_panel()
        self._refresh_transactions_table(select_tx_id=tx_id)

    def _on_reject_selected(self) -> None:
        tx_id = self._selected_tx_id()
        if not tx_id:
            messagebox.showinfo("Selection required", "Select a transaction in Review status.")
            return
        try:
            self.service.manual_reject_flagged(tx_id)
        except Exception as exc:
            messagebox.showwarning("Action not allowed", str(exc))
            return
        self._refresh_accounts_panel()
        self._refresh_transactions_table(select_tx_id=tx_id)

    def _refresh_accounts_panel(self) -> None:
        self._draw_account_limits()

    def _status_tag(self, status: TransactionStatus) -> Tuple[str, ...]:
        if status == TransactionStatus.APPROVED:
            return ("status_success",)
        if status == TransactionStatus.FLAGGED:
            return ("status_review",)
        if status == TransactionStatus.REJECTED:
            return ("status_blocked",)
        return ()

    def _refresh_transactions_table(self, select_tx_id: str | None = None) -> None:
        for row in self.tree.get_children():
            self.tree.delete(row)

        target_item: str | None = None
        for tx in reversed(self.service.transactions):
            item_id = self.tree.insert(
                "",
                "end",
                values=(
                    tx.tx_id,
                    tx.sender_id,
                    tx.receiver_id,
                    f"{tx.amount:,.2f} {tx.currency}",
                    tx.ip_country,
                    tx.risk_score,
                    tx.status.value,
                ),
                tags=self._status_tag(tx.status),
            )
            if select_tx_id and tx.tx_id == select_tx_id:
                target_item = item_id

        if target_item:
            self.tree.selection_set(target_item)
            self.tree.focus(target_item)
        elif self.tree.get_children():
            first = self.tree.get_children()[0]
            self.tree.selection_set(first)

        self._refresh_details()

    def _refresh_details(self) -> None:
        tx_id = self._selected_tx_id()
        self.details_text.configure(state="normal")
        self.details_text.delete("1.0", "end")

        notif_lines = self.service.notifications[:4]
        notif_str = "\n  * " + "\n  * ".join(notif_lines) if notif_lines else " No alerts yet"

        if not tx_id:
            self._draw_risk_meter(0)
            self.details_text.insert(
                "1.0",
                f"Select a transaction to inspect details.\n\nReal-Time Notifications:{notif_str}",
            )
            self.details_text.configure(state="disabled")
            return

        tx = self.service.get_transaction(tx_id)
        self._draw_risk_meter(tx.risk_score)
        reasons_str = "\n  - " + "\n  - ".join(tx.reasons) if tx.reasons else " None"
        history_str = "\n  - " + "\n  - ".join(tx.history) if tx.history else " None"
        content = (
            f"ID: {tx.tx_id} | Status: {tx.status.value} | Risk Score: {tx.risk_score}\n"
            f"Category: {tx.category} | Device: {tx.device_id} | IP Country: {tx.ip_country}\n"
            f"Reasons:{reasons_str}\n"
            f"History:{history_str}\n"
            f"Real-Time Notifications (Observer):{notif_str}"
        )
        self.details_text.insert("1.0", content)
        self.details_text.configure(state="disabled")


def build_demo_service() -> TransferProcessor:
    accounts = {
        "ACC-101": Account(
            account_id="ACC-101",
            owner="Amina S.",
            balance=1_850_000.0,
            pin_code="1111",
            home_country="KZ",
            recent_tx_count_1h=1,
            monthly_limit=2_000_000.0,
            spent_this_month=1_380_000.0,
            card_last4="4821",
        ),
        "ACC-102": Account(
            account_id="ACC-102",
            owner="Timur K.",
            balance=940_000.0,
            pin_code="2222",
            home_country="KZ",
            recent_tx_count_1h=0,
            monthly_limit=1_500_000.0,
            spent_this_month=210_000.0,
            card_last4="9034",
        ),
        "ACC-103": Account(
            account_id="ACC-103",
            owner="Dana M.",
            balance=3_200_000.0,
            pin_code="3333",
            home_country="KZ",
            recent_tx_count_1h=5,
            monthly_limit=4_000_000.0,
            spent_this_month=900_000.0,
            card_last4="1178",
        ),
    }

    # Chain of Responsibility setup
    status_validator = AccountStatusValidator()
    funds_validator = SufficientFundsValidator()
    status_validator.set_next(funds_validator)

    # Strategy setup
    rules: List[FraudRuleStrategy] = [
        HighAmountRule(threshold_kzt=500_000.0, points=35),
        ForeignIpRule(points=30),
        VelocityRule(max_tx_1h=5, points=25),
        MonthlyLimitRule(points=40),
    ]
    engine = FraudEngine(rules=rules, review_threshold=35, block_threshold=70)

    real_service = TransferService(
        accounts=accounts,
        engine=engine,
        validator_chain=status_validator,
    )
    return SecureTransferProxy(real_service)


if __name__ == "__main__":
    app = FraudApp(build_demo_service())
    app.mainloop()