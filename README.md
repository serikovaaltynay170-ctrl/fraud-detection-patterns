# Square Card • Anti-Fraud Transfer Monitor

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![GUI](https://img.shields.io/badge/GUI-Tkinter-green.svg)](https://docs.python.org/3/library/tkinter.html)
[![Course](https://img.shields.io/badge/IITU-SFT6212%20Design%20Pattern-orange.svg)]()

An academic software engineering project implementing a desktop-based **Online Banking and Fraud Detection System** using Python and Tkinter. Developed within the framework of the **SFT6212 Design Pattern** course at the International Information Technology University (IITU), this application demonstrates the practical integration of **Creational**, **Structural**, and **Behavioral** Gang of Four (GoF) design patterns alongside SOLID object-oriented design principles.

---

## 1. Abstract & Objectives

Modern financial systems require extensible, secure, and maintainable architectures capable of enforcing authentication, executing sequential validation checks, assessing transaction risks dynamically, and delivering real-time alerts without tightly coupling core business logic to specific rules or user interfaces.

The primary objectives of this project are to:
* Model a multi-stage banking transfer workflow with deterministic transaction lifecycle states.
* Decouple fraud-scoring heuristics from core transfer processing to enable seamless extensibility (Open/Closed Principle).
* Enforce access control and PIN-based authentication transparently via a structural proxy layer.
* Provide an interactive graphical interface for real-time monitoring, manual analyst review, and audit-history inspection.

---

## 2. System Architecture & Design Patterns

The application is structured around six GoF design patterns organized across three canonical categories:

| Category | Design Pattern | Key Classes / Interfaces | Architectural Role & Responsibility |
| :--- | :--- | :--- | :--- |
| **Creational** | **Builder** | `TransactionBuilder` | Constructs complex `Transaction` objects step-by-step via a fluent interface, validating mandatory invariants (distinct sender/receiver, positive amount) prior to instantiation. |
| **Structural** | **Proxy** | `TransferProcessor`, `SecureTransferProxy`, `TransferService` | Intercepts transfer requests to enforce PIN-based authentication (`PermissionError` on mismatch) before delegating execution to the real `TransferService`. |
| **Behavioral** | **State** | `TransactionState`, `PendingState`, `FlaggedForReviewState`, `ApprovedState`, `RejectedState` | Encapsulates lifecycle-specific behavior for transactions, preventing illegal state transitions (e.g., blocking an already approved transfer) and maintaining an audit trail. |
| **Behavioral** | **Chain of Responsibility** | `ValidationHandler`, `AccountStatusValidator`, `SufficientFundsValidator` | Processes each transfer through a sequential validation pipeline (checking account freeze status and KZT-converted balance sufficiency) before risk assessment. |
| **Behavioral** | **Strategy** | `FraudRuleStrategy`, `HighAmountRule`, `ForeignIpRule`, `VelocityRule`, `MonthlyLimitRule`, `FraudEngine` | Encapsulates interchangeable risk-scoring heuristics behind a common abstract interface. New detection rules can be added without modifying `FraudEngine`. |
| **Behavioral** | **Observer** | `NotificationObserver`, `RealTimeFeedObserver` | Decouples event generation from notification delivery, broadcasting real-time push, SMS/2FA, and security-block alerts to the monitoring feed. |

### SOLID Principles Applied
* **Single Responsibility Principle (SRP):** Validation, risk scoring, object construction, authentication, and UI rendering are isolated into dedicated classes.
* **Open/Closed Principle (OCP):** Additional `FraudRuleStrategy` implementations or `ValidationHandler` nodes can be introduced without altering existing engine or service logic.
* **Liskov Substitution Principle (LSP):** Concrete states, rules, validators, and `SecureTransferProxy` conform strictly to their respective abstract base classes and `Protocol` contracts.
* **Dependency Inversion Principle (DIP):** `FraudApp` depends on the `TransferProcessor` abstraction rather than a concrete service implementation, and `FraudEngine` relies on `FraudRuleStrategy`.

---

## 3. Repository Structure

```text
fraud-detection-patterns/
├── docs/
│   └── presentation.pdf    # Project defense presentation
├── project.py              # Core domain models, GoF patterns, and Tkinter GUI
├── .gitignore              # Excluded environment and IDE files
└── README.md               # Academic project documentation

```

---

## 4. Risk Scoring Model & Thresholds

All foreign-currency transfers are normalized to **Kazakhstani Tenge (KZT)** prior to validation and scoring using static reference exchange rates (`USD`: 500.0, `EUR`: 540.0, `RUB`: 5.2).

### Fraud Detection Rules (`FraudRuleStrategy`)

| Rule Class | Trigger Condition | Risk Points |
| --- | --- | --- |
| `HighAmountRule` | Converted amount $\ge 500{,}000\text{ KZT}$ | `+35` |
| `ForeignIpRule` | Transaction IP country differs from sender's home country (`KZ`) | `+30` |
| `VelocityRule` | Sender's hourly transaction count $\ge 5$ | `+25` |
| `MonthlyLimitRule` | `spent_this_month` + transfer amount exceeds `monthly_limit` | `+40` |

### Decision Thresholds (`FraudEngine`)

* **0 – 34 points (`Success` / `ApprovedState`):** Transfer executes automatically; balances and hourly counters are updated.
* **35 – 69 points (`Review` / `FlaggedForReviewState`):** Transfer is held in the manual review queue; an analyst may explicitly approve or block it via the GUI.
* **70+ points (`Blocked` / `RejectedState`):** Transfer is automatically rejected and logged as a security block.

---

## 5. Prerequisites & Installation

The project relies exclusively on the **Python Standard Library** (including `tkinter`, `abc`, `dataclasses`, `datetime`, `enum`, and `typing`). No external packages are required.

* **Requirements:** Python 3.10 or higher.

```bash
git clone [https://github.com/](https://github.com/)<serikovaaltynay170-ctrl>/<fraud-detection-patterns>.git
cd <REPOSITORY_NAME>
python project.py

```

---

## 6. Demo Accounts & Verification Scenarios

The application initializes with three pre-configured accounts for interactive testing:

| Account ID | Owner | Initial Balance | Monthly Limit | Spent This Month | 1h Tx Count | PIN |
| --- | --- | --- | --- | --- | --- | --- |
| `ACC-101` | Amina S. | 1,850,000 KZT | 2,000,000 KZT | 1,380,000 KZT | 1 | `1111` |
| `ACC-102` | Timur K. | 940,000 KZT | 1,500,000 KZT | 210,000 KZT | 0 | `2222` |
| `ACC-103` | Dana M. | 3,200,000 KZT | 4,000,000 KZT | 900,000 KZT | 5 | `3333` |

### Suggested Test Cases

1. **Authentication Failure (Proxy):** Submit a transfer from `ACC-101` with an invalid PIN (e.g., `9999`) to trigger `PermissionError`.
2. **Account Freeze (Chain of Responsibility):** Click **Freeze / Unfreeze Sender** for `ACC-101` and attempt a transfer to verify rejection at `AccountStatusValidator`.
3. **Standard Transfer (Approved):** Send `150,000 KZT` from `ACC-101` to `ACC-102` with IP country `KZ` (Risk Score: `0`).
4. **Manual Review (Flagged):** Send `550,000 KZT` from `ACC-101` to `ACC-102` with IP country `KZ` (Risk Score: `35`). Test the **Approve Review** and **Block Review** buttons.
5. **Automatic Block (Rejected):** Send `1,500 USD` (`750,000 KZT`) from `ACC-103` to `ACC-102` with IP country `US` (Risk Score: `90` — high amount + foreign IP + velocity spike).

---

## 7. Presentation & Documentation

* [Project Presentation (PDF)](docs/presentation.pdf)

---

## 8. Academic Information & References

* **Institution:** International Information Technology University (IITU), Almaty, Kazakhstan
* **Department:** Cybersecurity (`6B06301 - Computer Security`)
* **Course:** SFT6212 Design Pattern (Year 3, Semester 5, 2026)
* **Primary References:**
* Freeman, E., & Robson, E. (2020). *Head First Design Patterns: Building Extensible and Maintainable Object-Oriented Software*. O'Reilly Media.
* Gamma, E., Helm, R., Johnson, R., & Vlissides, J. (1994). *Design Patterns: Elements of Reusable Object-Oriented Software*. Addison-Wesley.
* Shvets, A. *Refactoring and Design Patterns*. https://refactoring.guru/design-patterns



```

