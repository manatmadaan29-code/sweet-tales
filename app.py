"""
Atelier Sweet Tales - Bakery Management System v3.0
With Quick Updates, Monthly P&L, Payment Tracking & Reconciliation
"""

import streamlit as st
import pandas as pd
import os
import shutil
from datetime import datetime, timedelta, date
from sqlalchemy import create_engine, Column, Integer, String, Float, Date, DateTime, Text, func
from sqlalchemy.orm import declarative_base, sessionmaker
from fpdf import FPDF
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
import calendar

# ============================================================================
# DATABASE SETUP
# ============================================================================

APP_DIR = Path(__file__).parent.resolve()
DB_PATH = APP_DIR / "bakery_data.db"
LOGO_PATH = APP_DIR / "logo.png"
IMPORT_FLAG = APP_DIR / ".data_imported"
BACKUP_DIR = Path.home() / "Desktop" / "SweetTales_Backups"

Base = declarative_base()
engine = create_engine(f"sqlite:///{DB_PATH}", echo=False)
Session = sessionmaker(bind=engine)


class Order(Base):
    __tablename__ = 'orders'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    invoice_number = Column(Integer, unique=True)
    order_number = Column(Integer)
    client_name = Column(String(200))
    date_of_order = Column(Date)
    delivery_date = Column(Date)
    mode = Column(String(50))
    total_aov = Column(Float, default=0)
    advance = Column(Float, default=0)
    balance = Column(Float, default=0)
    adv_pay_mode = Column(String(50))
    bal_pay_mode = Column(String(50))
    flavors = Column(String(500))
    notes = Column(Text)
    status = Column(String(50), default='Pending')
    source = Column(String(100))
    created_at = Column(DateTime, default=datetime.now)
    completed_at = Column(DateTime, nullable=True)
    month_year = Column(String(7))


class Expense(Base):
    __tablename__ = 'expenses'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    expense_number = Column(Integer)
    expense_name = Column(String(200))
    date_of_expense = Column(Date)
    amount = Column(Float, default=0)
    pay_mode = Column(String(50))
    note = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    month_year = Column(String(7))


class CashFlow(Base):
    __tablename__ = 'cash_flow'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(Date)
    description = Column(String(500))
    order_id = Column(Integer, nullable=True)
    expense_id = Column(Integer, nullable=True)
    pay_mode = Column(String(50))
    debit = Column(Float, default=0)
    credit = Column(Float, default=0)
    month_year = Column(String(7))
    entry_type = Column(String(50))  # 'advance', 'balance', 'expense'


class CustomOption(Base):
    """Store custom dropdown options"""
    __tablename__ = 'custom_options'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    category = Column(String(50))  # 'flavor', 'source', 'pay_mode'
    value = Column(String(200))
    is_active = Column(Integer, default=1)


Base.metadata.create_all(engine)


# ============================================================================
# DEFAULT OPTIONS & CUSTOM OPTIONS MANAGEMENT
# ============================================================================

DEFAULT_FLAVORS = [
    "Red Velvet", "Lotus Biscoff", "Classic Chocolate", "Vanilla Oreo",
    "Coffee Caramel", "Carrot Cake with Vanilla Buttercream", 
    "Carrot Cake with Maple Buttercream", "Vanilla with Mixed Berries",
    "Vanilla with Strawberries & Cream", "Chocolate Fudge", "Lemon Drizzle",
    "Black Forest", "Tiramisu", "Mango Passion", "Cookies & Cream"
]

DEFAULT_SOURCES = ["Insta", "M.place", "Phone", "Walk-in", "WhatsApp", "Facebook", "Referral", "Other"]

DEFAULT_PAY_MODES = ["Cash", "Paypal", "Bank MM", "Bank JB"]


def init_default_options():
    """Initialize default options if not exists."""
    session = Session()
    
    # Check if options exist
    existing = session.query(CustomOption).first()
    if not existing:
        # Add default flavors
        for flavor in DEFAULT_FLAVORS:
            session.add(CustomOption(category='flavor', value=flavor))
        
        # Add default sources
        for source in DEFAULT_SOURCES:
            session.add(CustomOption(category='source', value=source))
        
        # Add default pay modes
        for pm in DEFAULT_PAY_MODES:
            session.add(CustomOption(category='pay_mode', value=pm))
        
        session.commit()
    
    session.close()


def get_options(category):
    """Get active options for a category."""
    session = Session()
    options = session.query(CustomOption).filter(
        CustomOption.category == category,
        CustomOption.is_active == 1
    ).order_by(CustomOption.value).all()
    session.close()
    
    values = [o.value for o in options]
    
    # Return defaults if empty
    if not values:
        if category == 'flavor':
            return DEFAULT_FLAVORS
        elif category == 'source':
            return DEFAULT_SOURCES
        elif category == 'pay_mode':
            return DEFAULT_PAY_MODES
    
    return values


def add_option(category, value):
    """Add a new option."""
    session = Session()
    try:
        # Check if exists
        existing = session.query(CustomOption).filter(
            CustomOption.category == category,
            CustomOption.value == value
        ).first()
        
        if existing:
            existing.is_active = 1
        else:
            session.add(CustomOption(category=category, value=value))
        
        session.commit()
        return True, f"Added: {value}"
    except Exception as e:
        session.rollback()
        return False, str(e)
    finally:
        session.close()


def remove_option(category, value):
    """Deactivate an option."""
    session = Session()
    try:
        option = session.query(CustomOption).filter(
            CustomOption.category == category,
            CustomOption.value == value
        ).first()
        
        if option:
            option.is_active = 0
            session.commit()
            return True, f"Removed: {value}"
        return False, "Not found"
    except Exception as e:
        session.rollback()
        return False, str(e)
    finally:
        session.close()


def get_orders_for_calendar(start_date, end_date):
    """Get orders within a date range for calendar view."""
    session = Session()
    orders = session.query(Order).filter(
        Order.delivery_date >= start_date,
        Order.delivery_date <= end_date
    ).order_by(Order.delivery_date).all()
    session.close()
    return orders


# Initialize default options on module load
init_default_options()

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def get_next_invoice_number():
    session = Session()
    max_inv = session.query(func.max(Order.invoice_number)).scalar()
    session.close()
    return (max_inv or 0) + 1


def import_excel_data(excel_path, clear_existing=False):
    session = Session()
    
    try:
        if clear_existing:
            session.query(Order).delete()
            session.query(Expense).delete()
            session.query(CashFlow).delete()
            session.commit()
        
        xl = pd.ExcelFile(excel_path)
        max_inv = session.query(func.max(Order.invoice_number)).scalar() or 0
        
        # Import Orders
        df_orders = pd.read_excel(xl, sheet_name='Order Book', header=1)
        cols_order = ['Order #', 'Client Name', 'Date of order', 'Delivery date', 'Mode', 
                      'Total AOV', 'Adv', 'Bal', 'Adv Pay Mode', 'Bal Pay Mode', 
                      'Flavors', 'Notes', 'Status', 'Source']
        df_orders = df_orders[[c for c in cols_order if c in df_orders.columns]].copy()
        df_orders = df_orders.dropna(subset=['Order #', 'Client Name'], how='all')
        
        for _, row in df_orders.iterrows():
            order_date = pd.to_datetime(row['Date of order']).date() if pd.notna(row['Date of order']) else None
            delivery_date = pd.to_datetime(row['Delivery date']).date() if pd.notna(row['Delivery date']) else None
            
            # Use delivery date month for P&L tracking
            month_year = delivery_date.strftime('%Y-%m') if delivery_date else (order_date.strftime('%Y-%m') if order_date else None)
            
            max_inv += 1
            adv_pay_mode = str(row['Adv Pay Mode']) if pd.notna(row['Adv Pay Mode']) else ''
            bal_pay_mode = str(row['Bal Pay Mode']) if pd.notna(row['Bal Pay Mode']) else ''
            status = str(row['Status']) if pd.notna(row['Status']) else 'Pending'
            advance = float(row['Adv']) if pd.notna(row['Adv']) else 0
            balance = float(row['Bal']) if pd.notna(row['Bal']) else 0
            
            order = Order(
                invoice_number=max_inv,
                order_number=int(row['Order #']) if pd.notna(row['Order #']) else None,
                client_name=str(row['Client Name']) if pd.notna(row['Client Name']) else '',
                date_of_order=order_date,
                delivery_date=delivery_date,
                mode=str(row['Mode']) if pd.notna(row['Mode']) else 'Pickup',
                total_aov=float(row['Total AOV']) if pd.notna(row['Total AOV']) else 0,
                advance=advance,
                balance=balance,
                adv_pay_mode=adv_pay_mode,
                bal_pay_mode=bal_pay_mode,
                flavors=str(row['Flavors']) if pd.notna(row['Flavors']) else '',
                notes=str(row['Notes']) if pd.notna(row['Notes']) else '',
                status=status,
                source=str(row['Source']) if pd.notna(row['Source']) else '',
                month_year=month_year
            )
            session.add(order)
            session.flush()
            
            # Record advance payment
            if advance > 0 and adv_pay_mode and adv_pay_mode != 'nan':
                cf = CashFlow(
                    date=order_date,
                    description=f"Advance - {order.client_name}",
                    order_id=order.id,
                    pay_mode=adv_pay_mode,
                    debit=advance,
                    credit=0,
                    month_year=month_year,
                    entry_type='advance'
                )
                session.add(cf)
            
            # Record balance if order is Done
            if status == 'Done' and balance > 0 and bal_pay_mode and bal_pay_mode != 'nan':
                cf = CashFlow(
                    date=delivery_date or order_date,
                    description=f"Balance - {order.client_name}",
                    order_id=order.id,
                    pay_mode=bal_pay_mode,
                    debit=balance,
                    credit=0,
                    month_year=month_year,
                    entry_type='balance'
                )
                session.add(cf)
        
        # Import Expenses
        df_expenses = pd.read_excel(xl, sheet_name='Expense Book', header=1)
        cols_exp = ['Expense #', 'Expense Name', 'Date of expense', 'Amount $', 'Pay Mode', 'Note']
        df_expenses = df_expenses[[c for c in cols_exp if c in df_expenses.columns]].copy()
        df_expenses = df_expenses.dropna(subset=['Expense Name'], how='all')
        
        for _, row in df_expenses.iterrows():
            if pd.notna(row['Expense Name']) and pd.notna(row.get('Amount $')):
                exp_date = pd.to_datetime(row['Date of expense']).date() if pd.notna(row['Date of expense']) else None
                amount = float(row['Amount $']) if pd.notna(row['Amount $']) else 0
                pay_mode = str(row['Pay Mode']) if pd.notna(row['Pay Mode']) else ''
                month_year = exp_date.strftime('%Y-%m') if exp_date else None
                
                expense = Expense(
                    expense_number=int(row['Expense #']) if pd.notna(row['Expense #']) else None,
                    expense_name=str(row['Expense Name']),
                    date_of_expense=exp_date,
                    amount=amount,
                    pay_mode=pay_mode,
                    note=str(row['Note']) if pd.notna(row.get('Note')) else '',
                    month_year=month_year
                )
                session.add(expense)
                session.flush()
                
                if amount > 0 and pay_mode and pay_mode != 'nan':
                    cf = CashFlow(
                        date=exp_date,
                        description=f"Expense - {row['Expense Name']}",
                        expense_id=expense.id,
                        pay_mode=pay_mode,
                        debit=0,
                        credit=amount,
                        month_year=month_year,
                        entry_type='expense'
                    )
                    session.add(cf)
        
        session.commit()
        IMPORT_FLAG.touch()
        return True, "Data imported successfully!"
    except Exception as e:
        session.rollback()
        return False, f"Error: {str(e)}"
    finally:
        session.close()


def get_monthly_pnl(month_filter=None):
    """Get detailed P&L for a month."""
    session = Session()
    
    if month_filter and month_filter != "All Time":
        orders = session.query(Order).filter(Order.month_year == month_filter).all()
        expenses = session.query(Expense).filter(Expense.month_year == month_filter).all()
        cash_flows = session.query(CashFlow).filter(CashFlow.month_year == month_filter).all()
    else:
        orders = session.query(Order).all()
        expenses = session.query(Expense).all()
        cash_flows = session.query(CashFlow).all()
    
    session.close()
    
    # Calculate totals
    total_booked = sum(o.total_aov or 0 for o in orders)
    total_advance_expected = sum(o.advance or 0 for o in orders)
    total_balance_expected = sum(o.balance or 0 for o in orders)
    
    # Completed orders
    done_orders = [o for o in orders if o.status == 'Done']
    pending_orders = [o for o in orders if o.status == 'Pending']
    
    total_collected = sum(o.total_aov or 0 for o in done_orders)
    pending_balance = sum(o.balance or 0 for o in pending_orders)
    
    # Cash flow actuals
    advance_received = sum(cf.debit for cf in cash_flows if cf.entry_type == 'advance')
    balance_received = sum(cf.debit for cf in cash_flows if cf.entry_type == 'balance')
    total_income = advance_received + balance_received
    
    total_expenses = sum(e.amount or 0 for e in expenses)
    
    # By payment mode
    income_by_mode = {'Cash': 0, 'Paypal': 0, 'Bank MM': 0, 'Bank JB': 0}
    expense_by_mode = {'Cash': 0, 'Paypal': 0, 'Bank MM': 0, 'Bank JB': 0}
    
    for cf in cash_flows:
        if cf.pay_mode in income_by_mode:
            if cf.entry_type in ['advance', 'balance']:
                income_by_mode[cf.pay_mode] += cf.debit or 0
            elif cf.entry_type == 'expense':
                expense_by_mode[cf.pay_mode] += cf.credit or 0
    
    return {
        'total_booked': total_booked,
        'total_advance_expected': total_advance_expected,
        'total_balance_expected': total_balance_expected,
        'advance_received': advance_received,
        'balance_received': balance_received,
        'total_income': total_income,
        'total_collected': total_collected,
        'pending_balance': pending_balance,
        'total_expenses': total_expenses,
        'net_profit': total_income - total_expenses,
        'order_count': len(orders),
        'done_count': len(done_orders),
        'pending_count': len(pending_orders),
        'income_by_mode': income_by_mode,
        'expense_by_mode': expense_by_mode
    }


def get_reconciliation_status(month_filter=None):
    """Check if books balance."""
    session = Session()
    
    if month_filter and month_filter != "All Time":
        orders = session.query(Order).filter(Order.month_year == month_filter).all()
        cash_flows = session.query(CashFlow).filter(CashFlow.month_year == month_filter).all()
    else:
        orders = session.query(Order).all()
        cash_flows = session.query(CashFlow).all()
    
    session.close()
    
    issues = []
    
    # Check 1: Advance payments recorded
    for order in orders:
        if order.advance and order.advance > 0:
            cf_advance = [cf for cf in cash_flows if cf.order_id == order.id and cf.entry_type == 'advance']
            recorded_advance = sum(cf.debit for cf in cf_advance)
            if abs(recorded_advance - order.advance) > 0.01:
                issues.append(f"⚠️ {order.client_name}: Advance mismatch (Expected ${order.advance:.2f}, Recorded ${recorded_advance:.2f})")
    
    # Check 2: Balance payments for Done orders
    done_orders = [o for o in orders if o.status == 'Done']
    for order in done_orders:
        if order.balance and order.balance > 0:
            cf_balance = [cf for cf in cash_flows if cf.order_id == order.id and cf.entry_type == 'balance']
            recorded_balance = sum(cf.debit for cf in cf_balance)
            if abs(recorded_balance - order.balance) > 0.01:
                issues.append(f"⚠️ {order.client_name}: Balance not recorded (Expected ${order.balance:.2f}, Recorded ${recorded_balance:.2f})")
            if not order.bal_pay_mode or order.bal_pay_mode == 'nan':
                issues.append(f"⚠️ {order.client_name}: Balance payment mode not set")
    
    # Check 3: Total reconciliation
    total_advance_expected = sum(o.advance or 0 for o in orders)
    total_balance_done = sum(o.balance or 0 for o in done_orders)
    
    total_advance_recorded = sum(cf.debit for cf in cash_flows if cf.entry_type == 'advance')
    total_balance_recorded = sum(cf.debit for cf in cash_flows if cf.entry_type == 'balance')
    
    summary = {
        'advance_expected': total_advance_expected,
        'advance_recorded': total_advance_recorded,
        'advance_match': abs(total_advance_expected - total_advance_recorded) < 0.01,
        'balance_expected': total_balance_done,
        'balance_recorded': total_balance_recorded,
        'balance_match': abs(total_balance_done - total_balance_recorded) < 0.01,
        'issues': issues,
        'is_balanced': len(issues) == 0
    }
    
    return summary


def get_available_months():
    session = Session()
    order_months = session.query(Order.month_year).distinct().all()
    expense_months = session.query(Expense.month_year).distinct().all()
    session.close()
    
    months = set()
    for (m,) in order_months:
        if m:
            months.add(m)
    for (m,) in expense_months:
        if m:
            months.add(m)
    
    return sorted(list(months), reverse=True)


def backup_database():
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = BACKUP_DIR / f"bakery_backup_{timestamp}.db"
        shutil.copy2(DB_PATH, backup_path)
        return True, str(backup_path)
    except Exception as e:
        return False, str(e)


def get_all_orders(month_filter=None):
    session = Session()
    query = session.query(Order)
    if month_filter and month_filter != "All Time":
        query = query.filter(Order.month_year == month_filter)
    orders = query.order_by(Order.delivery_date.desc()).all()
    session.close()
    return orders


def get_all_expenses(month_filter=None):
    session = Session()
    query = session.query(Expense)
    if month_filter and month_filter != "All Time":
        query = query.filter(Expense.month_year == month_filter)
    expenses = query.order_by(Expense.date_of_expense.desc()).all()
    session.close()
    return expenses


def get_orders_due_tomorrow():
    session = Session()
    tomorrow = datetime.now().date() + timedelta(days=1)
    orders = session.query(Order).filter(
        Order.delivery_date == tomorrow,
        Order.status == 'Pending'
    ).all()
    session.close()
    return orders


def search_orders(search_term, month_filter=None):
    """Search orders by client name."""
    session = Session()
    query = session.query(Order)
    if month_filter and month_filter != "All Time":
        query = query.filter(Order.month_year == month_filter)
    
    orders = query.filter(Order.client_name.ilike(f'%{search_term}%')).order_by(Order.delivery_date.desc()).all()
    session.close()
    return orders


def add_order(order_data):
    session = Session()
    try:
        next_inv = get_next_invoice_number()
        max_num = session.query(func.max(Order.order_number)).scalar()
        next_order_num = (max_num or 0) + 1
        
        order_date = order_data['date_of_order']
        delivery_date = order_data['delivery_date']
        month_year = delivery_date.strftime('%Y-%m') if delivery_date else order_date.strftime('%Y-%m')
        
        order = Order(
            invoice_number=next_inv,
            order_number=next_order_num,
            client_name=order_data['client_name'],
            date_of_order=order_date,
            delivery_date=delivery_date,
            mode=order_data['mode'],
            total_aov=order_data['total_aov'],
            advance=order_data['advance'],
            balance=order_data['balance'],
            adv_pay_mode=order_data['adv_pay_mode'],
            bal_pay_mode='',
            flavors=order_data['flavors'],
            notes=order_data['notes'],
            status='Pending',
            source=order_data['source'],
            month_year=month_year
        )
        session.add(order)
        session.flush()
        
        # Record advance
        if order.advance > 0 and order.adv_pay_mode:
            cf = CashFlow(
                date=order_date,
                description=f"Advance - {order.client_name}",
                order_id=order.id,
                pay_mode=order.adv_pay_mode,
                debit=order.advance,
                credit=0,
                month_year=month_year,
                entry_type='advance'
            )
            session.add(cf)
        
        session.commit()
        return True, f"Order #{next_order_num} (INV-{next_inv:04d}) added!"
    except Exception as e:
        session.rollback()
        return False, f"Error: {str(e)}"
    finally:
        session.close()


def add_expense(expense_data):
    session = Session()
    try:
        max_num = session.query(func.max(Expense.expense_number)).scalar()
        next_num = (max_num or 0) + 1
        
        exp_date = expense_data['date_of_expense']
        month_year = exp_date.strftime('%Y-%m') if exp_date else None
        
        expense = Expense(
            expense_number=next_num,
            expense_name=expense_data['expense_name'],
            date_of_expense=exp_date,
            amount=expense_data['amount'],
            pay_mode=expense_data['pay_mode'],
            note=expense_data['note'],
            month_year=month_year
        )
        session.add(expense)
        session.flush()
        
        if expense.amount > 0:
            cf = CashFlow(
                date=exp_date,
                description=f"Expense - {expense.expense_name}",
                expense_id=expense.id,
                pay_mode=expense.pay_mode,
                debit=0,
                credit=expense.amount,
                month_year=month_year,
                entry_type='expense'
            )
            session.add(cf)
        
        session.commit()
        return True, f"Expense #{next_num} added!"
    except Exception as e:
        session.rollback()
        return False, f"Error: {str(e)}"
    finally:
        session.close()


def complete_order(order_id, bal_pay_mode):
    """Complete an order and record balance payment."""
    session = Session()
    try:
        order = session.query(Order).filter(Order.id == order_id).first()
        if not order:
            return False, "Order not found"
        
        order.status = 'Done'
        order.bal_pay_mode = bal_pay_mode
        order.completed_at = datetime.now()
        
        # Record balance payment
        if order.balance > 0:
            cf = CashFlow(
                date=datetime.now().date(),
                description=f"Balance - {order.client_name}",
                order_id=order.id,
                pay_mode=bal_pay_mode,
                debit=order.balance,
                credit=0,
                month_year=order.month_year,
                entry_type='balance'
            )
            session.add(cf)
        
        session.commit()
        return True, f"✅ Order completed! ${order.balance:.2f} → {bal_pay_mode}"
    except Exception as e:
        session.rollback()
        return False, f"Error: {str(e)}"
    finally:
        session.close()


def update_order(order_id, updates):
    session = Session()
    try:
        order = session.query(Order).filter(Order.id == order_id).first()
        if not order:
            return False, "Order not found"
        
        for key, value in updates.items():
            if hasattr(order, key):
                setattr(order, key, value)
        
        # Update month_year based on delivery date
        if order.delivery_date:
            order.month_year = order.delivery_date.strftime('%Y-%m')
        
        session.commit()
        return True, "Order updated!"
    except Exception as e:
        session.rollback()
        return False, f"Error: {str(e)}"
    finally:
        session.close()


def delete_order(order_id):
    session = Session()
    try:
        session.query(CashFlow).filter(CashFlow.order_id == order_id).delete()
        session.query(Order).filter(Order.id == order_id).delete()
        session.commit()
        return True, "Order deleted!"
    except Exception as e:
        session.rollback()
        return False, f"Error: {str(e)}"
    finally:
        session.close()


def update_expense(expense_id, updates):
    session = Session()
    try:
        expense = session.query(Expense).filter(Expense.id == expense_id).first()
        if not expense:
            return False, "Expense not found"
        
        for key, value in updates.items():
            if hasattr(expense, key):
                setattr(expense, key, value)
        
        if expense.date_of_expense:
            expense.month_year = expense.date_of_expense.strftime('%Y-%m')
        
        session.commit()
        return True, "Expense updated!"
    except Exception as e:
        session.rollback()
        return False, f"Error: {str(e)}"
    finally:
        session.close()


def delete_expense(expense_id):
    session = Session()
    try:
        session.query(CashFlow).filter(CashFlow.expense_id == expense_id).delete()
        session.query(Expense).filter(Expense.id == expense_id).delete()
        session.commit()
        return True, "Expense deleted!"
    except Exception as e:
        session.rollback()
        return False, f"Error: {str(e)}"
    finally:
        session.close()


def get_order_by_id(order_id):
    session = Session()
    order = session.query(Order).filter(Order.id == order_id).first()
    session.close()
    return order


def get_flavor_stats(month_filter=None):
    session = Session()
    query = session.query(Order)
    if month_filter and month_filter != "All Time":
        query = query.filter(Order.month_year == month_filter)
    orders = query.all()
    session.close()
    
    flavor_counts = {}
    for order in orders:
        if order.flavors and order.flavors != 'nan' and order.flavors.strip():
            flavor = order.flavors.strip()
            flavor_counts[flavor] = flavor_counts.get(flavor, 0) + 1
    
    return flavor_counts


# ============================================================================
# PDF INVOICE
# ============================================================================

class InvoicePDF(FPDF):
    def __init__(self, logo_path=None):
        super().__init__()
        self.logo_path = logo_path
        
    def header(self):
        if self.logo_path and os.path.exists(self.logo_path):
            self.image(self.logo_path, 10, 8, 40)
        
        self.set_font('Helvetica', 'B', 20)
        self.set_text_color(199, 21, 133)
        self.cell(0, 10, 'Atelier Sweet Tales', 0, 1, 'C')
        
        self.set_font('Helvetica', 'I', 10)
        self.set_text_color(100, 100, 100)
        self.cell(0, 5, 'Our soul goes into the design, Heart goes into the batter', 0, 1, 'C')
        self.ln(10)
        
    def footer(self):
        self.set_y(-15)
        self.set_font('Helvetica', 'I', 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 10, 'Thank you for your order!', 0, 0, 'C')


def generate_invoice(order):
    logo_path = str(LOGO_PATH) if LOGO_PATH.exists() else None
    pdf = InvoicePDF(logo_path)
    pdf.add_page()
    
    pdf.set_font('Helvetica', 'B', 16)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(0, 10, 'INVOICE', 0, 1, 'C')
    pdf.ln(5)
    
    pdf.set_fill_color(255, 240, 245)
    pdf.rect(10, pdf.get_y(), 190, 20, 'F')
    
    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(95, 7, f'Invoice #: INV-{order.invoice_number:04d}', 0, 0)
    pdf.cell(95, 7, f'Date: {datetime.now().strftime("%B %d, %Y")}', 0, 1)
    
    pdf.set_font('Helvetica', '', 10)
    pdf.cell(95, 7, f'Delivery: {order.delivery_date.strftime("%B %d, %Y") if order.delivery_date else "TBD"}', 0, 0)
    pdf.cell(95, 7, f'Mode: {order.mode}', 0, 1)
    
    pdf.ln(10)
    
    pdf.set_font('Helvetica', 'B', 12)
    pdf.set_text_color(199, 21, 133)
    pdf.cell(0, 8, 'Bill To:', 0, 1)
    
    pdf.set_font('Helvetica', '', 11)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(0, 6, order.client_name, 0, 1)
    
    pdf.ln(10)
    
    pdf.set_fill_color(199, 21, 133)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font('Helvetica', 'B', 10)
    pdf.cell(130, 8, 'Description', 1, 0, 'C', True)
    pdf.cell(60, 8, 'Amount', 1, 1, 'C', True)
    
    pdf.set_text_color(0, 0, 0)
    pdf.set_font('Helvetica', '', 10)
    
    flavor_text = order.flavors if order.flavors and order.flavors != 'nan' else 'Custom Order'
    pdf.cell(130, 8, flavor_text, 1, 0)
    pdf.cell(60, 8, f'${order.total_aov:.2f}', 1, 1, 'R')
    
    if order.notes and order.notes != 'nan':
        pdf.set_font('Helvetica', 'I', 9)
        pdf.cell(190, 6, f'Notes: {order.notes}', 0, 1)
    
    pdf.ln(10)
    
    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(130, 8, 'Total:', 0, 0, 'R')
    pdf.cell(60, 8, f'${order.total_aov:.2f}', 0, 1, 'R')
    
    pdf.set_font('Helvetica', '', 10)
    pdf.set_text_color(0, 128, 0)
    pdf.cell(130, 8, 'Advance Paid:', 0, 0, 'R')
    pdf.cell(60, 8, f'${order.advance:.2f}', 0, 1, 'R')
    
    pdf.set_text_color(199, 21, 133)
    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(130, 8, 'Balance Due:', 0, 0, 'R')
    pdf.cell(60, 8, f'${order.balance:.2f}', 0, 1, 'R')
    
    output_path = APP_DIR / f"invoice_{order.invoice_number}.pdf"
    pdf.output(str(output_path))
    return str(output_path)


# ============================================================================
# STREAMLIT APP
# ============================================================================

def main():
    st.set_page_config(
        page_title="Sweet Tales",
        page_icon="🧁",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    st.markdown("""
        <style>
        .main-header { font-size: 2.2rem; color: #C71585; text-align: center; }
        .tagline { font-size: 0.9rem; color: #888; text-align: center; font-style: italic; }
        .big-metric { font-size: 1.8rem; font-weight: bold; }
        .good { color: #28a745; }
        .bad { color: #dc3545; }
        .stButton>button { background-color: #C71585; color: white; }
        </style>
    """, unsafe_allow_html=True)
    
    # Sidebar
    with st.sidebar:
        if LOGO_PATH.exists():
            st.image(str(LOGO_PATH), width=150)
        
        st.markdown("## 🧁 Sweet Tales")
        
        # Month filter
        available_months = get_available_months()
        month_options = ["All Time"] + available_months
        
        selected_month = st.selectbox("📅 Period", month_options, index=0)
        
        if selected_month != "All Time":
            year, month = selected_month.split('-')
            st.caption(f"📆 {calendar.month_name[int(month)]} {year}")
        
        st.markdown("---")
        
        page = st.radio(
            "Menu",
            ["🏠 Dashboard", "⚡ Quick Update", "📦 Orders", "💸 Expenses", 
             "➕ Add New", "📊 Monthly P&L", "🧾 Invoices", "⚙️ Settings"],
            label_visibility="collapsed"
        )
        
        st.markdown("---")
        
        if st.button("💾 Backup", use_container_width=True):
            success, path = backup_database()
            if success:
                st.success("Backed up!")
            else:
                st.error(path)
    
    # Route pages
    if page == "🏠 Dashboard":
        show_dashboard(selected_month)
    elif page == "⚡ Quick Update":
        show_quick_update(selected_month)
    elif page == "📦 Orders":
        show_orders(selected_month)
    elif page == "💸 Expenses":
        show_expenses(selected_month)
    elif page == "➕ Add New":
        show_add_forms()
    elif page == "📊 Monthly P&L":
        show_monthly_pnl(selected_month)
    elif page == "🧾 Invoices":
        show_invoices(selected_month)
    elif page == "⚙️ Settings":
        show_settings()


def show_dashboard(month_filter):
    st.markdown('<h1 class="main-header">🧁 Atelier Sweet Tales</h1>', unsafe_allow_html=True)
    st.markdown('<p class="tagline">Our soul goes into the design, Heart goes into the batter</p>', unsafe_allow_html=True)
    
    period = f"**{month_filter}**" if month_filter != "All Time" else "**All Time**"
    st.markdown(f"### Dashboard - {period}")
    
    # Morning Alert
    orders_tomorrow = get_orders_due_tomorrow()
    if orders_tomorrow:
        st.error(f"🌅 **{len(orders_tomorrow)} ORDER(S) DUE TOMORROW!**")
        for order in orders_tomorrow[:5]:
            st.warning(f"**{order.client_name}** - {order.flavors if order.flavors != 'nan' else 'Custom'} - ${order.total_aov:.2f} ({order.mode})")
    
    st.markdown("---")
    
    # P&L Summary
    pnl = get_monthly_pnl(month_filter)
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric("📒 Total Booked", f"${pnl['total_booked']:.2f}", f"{pnl['order_count']} orders")
    
    with col2:
        st.metric("💰 Cash Received", f"${pnl['total_income']:.2f}", 
                  f"Adv: ${pnl['advance_received']:.2f} + Bal: ${pnl['balance_received']:.2f}")
    
    with col3:
        st.metric("💸 Expenses", f"${pnl['total_expenses']:.2f}")
    
    with col4:
        profit_color = "normal" if pnl['net_profit'] >= 0 else "inverse"
        st.metric("📈 Net Profit", f"${pnl['net_profit']:.2f}", delta_color=profit_color)
    
    st.markdown("---")
    
    # CALENDAR VIEW
    st.markdown("### 📅 Order Calendar")
    
    # Calendar navigation
    if 'calendar_date' not in st.session_state:
        st.session_state['calendar_date'] = datetime.now().date()
    
    cal_col1, cal_col2, cal_col3 = st.columns([1, 2, 1])
    
    with cal_col1:
        if st.button("◀ Previous Week"):
            st.session_state['calendar_date'] -= timedelta(days=7)
            st.rerun()
    
    with cal_col2:
        current_date = st.session_state['calendar_date']
        # Start of week (Monday)
        start_of_week = current_date - timedelta(days=current_date.weekday())
        end_of_week = start_of_week + timedelta(days=6)
        st.markdown(f"**{start_of_week.strftime('%b %d')} - {end_of_week.strftime('%b %d, %Y')}**")
    
    with cal_col3:
        if st.button("Next Week ▶"):
            st.session_state['calendar_date'] += timedelta(days=7)
            st.rerun()
    
    # Get orders for this week
    week_orders = get_orders_for_calendar(start_of_week, end_of_week)
    
    # Create calendar grid
    day_cols = st.columns(7)
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    
    for i, col in enumerate(day_cols):
        day_date = start_of_week + timedelta(days=i)
        day_orders = [o for o in week_orders if o.delivery_date == day_date]
        
        with col:
            # Header with date
            is_today = day_date == datetime.now().date()
            header_style = "🔵 " if is_today else ""
            st.markdown(f"**{header_style}{day_names[i]}**")
            st.caption(day_date.strftime('%d'))
            
            # Show orders for this day
            if day_orders:
                for order in day_orders:
                    status_color = "🟢" if order.status == "Done" else "🟡"
                    st.markdown(f"{status_color} **{order.client_name[:10]}**")
                    if order.flavors and order.flavors != 'nan':
                        st.caption(order.flavors[:15])
                    st.caption(f"${order.total_aov:.0f}")
                    st.markdown("---")
            else:
                st.caption("No orders")
    
    # Today button
    if st.button("📍 Go to Today"):
        st.session_state['calendar_date'] = datetime.now().date()
        st.rerun()
    
    st.markdown("---")
    
    # Selected day details (click to expand)
    st.markdown("### 📋 Orders This Week")
    
    if week_orders:
        for order in week_orders:
            status_icon = "🟢" if order.status == "Done" else "🟡"
            del_date = order.delivery_date.strftime('%a %b %d') if order.delivery_date else "TBD"
            
            with st.expander(f"{status_icon} {del_date} | {order.client_name} | ${order.total_aov:.2f}"):
                col1, col2 = st.columns(2)
                
                with col1:
                    st.write(f"**Client:** {order.client_name}")
                    st.write(f"**Flavor:** {order.flavors if order.flavors != 'nan' else 'Custom'}")
                    st.write(f"**Mode:** {order.mode}")
                
                with col2:
                    st.write(f"**Total:** ${order.total_aov:.2f}")
                    st.write(f"**Balance Due:** ${order.balance:.2f}")
                    st.write(f"**Status:** {order.status}")
                
                if order.notes and order.notes != 'nan':
                    st.write(f"**Notes:** {order.notes}")
                
                # Quick complete button
                if order.status == 'Pending':
                    pay_mode = st.selectbox(
                        "Payment received in:",
                        get_options('pay_mode'),
                        key=f"cal_pay_{order.id}"
                    )
                    if st.button(f"✅ Complete Order", key=f"cal_complete_{order.id}"):
                        success, msg = complete_order(order.id, pay_mode)
                        if success:
                            st.success(msg)
                            st.rerun()
    else:
        st.info("No orders this week")
    
    st.markdown("---")
    
    # Cash Position by Account
    st.markdown("### 💳 Cash Position by Account")
    
    col1, col2, col3, col4 = st.columns(4)
    accounts = [
        ("💵 Cash", "Cash", col1),
        ("🅿️ PayPal", "Paypal", col2),
        ("🏦 Bank MM", "Bank MM", col3),
        ("🏦 Bank JB", "Bank JB", col4)
    ]
    
    for label, key, col in accounts:
        with col:
            income = pnl['income_by_mode'].get(key, 0)
            expense = pnl['expense_by_mode'].get(key, 0)
            balance = income - expense
            
            st.markdown(f"**{label}**")
            st.markdown(f"⬆️ In: ${income:.2f}")
            st.markdown(f"⬇️ Out: ${expense:.2f}")
            color = "green" if balance >= 0 else "red"
            st.markdown(f"**Balance: :blue[${balance:.2f}]**")
    
    st.markdown("---")
    
    # Reconciliation Status
    recon = get_reconciliation_status(month_filter)
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("### ✅ Reconciliation Check")
        
        if recon['is_balanced']:
            st.success("✅ All books balanced!")
        else:
            st.warning(f"⚠️ {len(recon['issues'])} issue(s) found")
            for issue in recon['issues'][:5]:
                st.write(issue)
        
        st.markdown("---")
        st.markdown("**Summary:**")
        adv_status = "✅" if recon['advance_match'] else "❌"
        bal_status = "✅" if recon['balance_match'] else "❌"
        st.write(f"{adv_status} Advances: Expected ${recon['advance_expected']:.2f} | Recorded ${recon['advance_recorded']:.2f}")
        st.write(f"{bal_status} Balances: Expected ${recon['balance_expected']:.2f} | Recorded ${recon['balance_recorded']:.2f}")
    
    with col2:
        st.markdown("### 📦 Pending Orders")
        pending = [o for o in get_all_orders(month_filter) if o.status == 'Pending'][:8]
        
        if pending:
            for order in pending:
                col_a, col_b, col_c = st.columns([2, 1, 1])
                col_a.write(f"**{order.client_name}**")
                col_b.write(f"${order.balance:.2f} due")
                if col_c.button("✓", key=f"dash_complete_{order.id}"):
                    st.session_state['completing_order'] = order.id
                    st.rerun()
        else:
            st.info("No pending orders!")
    
    # Complete order modal
    if 'completing_order' in st.session_state:
        order = get_order_by_id(st.session_state['completing_order'])
        if order:
            st.markdown("---")
            st.markdown(f"### 💳 Complete Order: {order.client_name}")
            st.write(f"Balance to collect: **${order.balance:.2f}**")
            
            bal_mode = st.selectbox(
                "Where did you receive the payment?",
                get_options('pay_mode'),
                key="complete_payment_mode"
            )
            
            c1, c2 = st.columns(2)
            if c1.button("✅ Confirm & Complete", use_container_width=True, type="primary"):
                success, msg = complete_order(order.id, bal_mode)
                if success:
                    st.success(msg)
                    del st.session_state['completing_order']
                    st.rerun()
                else:
                    st.error(msg)
            
            if c2.button("❌ Cancel", use_container_width=True):
                del st.session_state['completing_order']
                st.rerun()


def show_quick_update(month_filter):
    """Quick search and update orders."""
    st.markdown("## ⚡ Quick Update")
    st.markdown("Search by name, quickly complete orders or update status")
    
    pay_mode_options = get_options('pay_mode')
    
    search_term = st.text_input("🔍 Search client name", "", placeholder="Type a name...")
    
    if search_term:
        orders = search_orders(search_term, month_filter)
        
        if orders:
            st.markdown(f"**Found {len(orders)} order(s)**")
            
            for order in orders:
                with st.container():
                    st.markdown("---")
                    col1, col2, col3, col4 = st.columns([2, 1, 1, 2])
                    
                    with col1:
                        st.markdown(f"**{order.client_name}**")
                        st.caption(f"INV-{order.invoice_number:04d} | {order.flavors if order.flavors != 'nan' else 'Custom'}")
                    
                    with col2:
                        st.write(f"Total: ${order.total_aov:.2f}")
                        st.write(f"Balance: ${order.balance:.2f}")
                    
                    with col3:
                        status_icon = "🟢" if order.status == "Done" else "🟡"
                        st.write(f"{status_icon} {order.status}")
                        if order.delivery_date:
                            st.caption(f"📅 {order.delivery_date.strftime('%b %d')}")
                    
                    with col4:
                        if order.status == 'Pending':
                            pay_mode = st.selectbox(
                                "Payment received in:",
                                pay_mode_options,
                                key=f"quick_pay_{order.id}"
                            )
                            if st.button(f"✅ Complete (${order.balance:.2f} → {pay_mode})", key=f"quick_complete_{order.id}"):
                                success, msg = complete_order(order.id, pay_mode)
                                if success:
                                    st.success(msg)
                                    st.rerun()
                                else:
                                    st.error(msg)
                        else:
                            st.success("✅ Completed")
                            if order.bal_pay_mode:
                                st.caption(f"Paid via: {order.bal_pay_mode}")
        else:
            st.info("No orders found matching that name")
    else:
        st.info("👆 Start typing a client name to search")
        
        # Show recent pending orders
        st.markdown("---")
        st.markdown("### 🕐 Recent Pending Orders")
        
        pending = [o for o in get_all_orders(month_filter) if o.status == 'Pending'][:10]
        
        for order in pending:
            col1, col2, col3, col4 = st.columns([2, 1, 1, 2])
            
            with col1:
                st.write(f"**{order.client_name}**")
            with col2:
                st.write(f"${order.balance:.2f} due")
            with col3:
                if order.delivery_date:
                    st.write(f"📅 {order.delivery_date.strftime('%b %d')}")
            with col4:
                pay_mode = st.selectbox(
                    "Pay mode",
                    pay_mode_options,
                    key=f"recent_pay_{order.id}",
                    label_visibility="collapsed"
                )
                if st.button("✅", key=f"recent_complete_{order.id}"):
                    success, msg = complete_order(order.id, pay_mode)
                    if success:
                        st.success(msg)
                        st.rerun()


def show_orders(month_filter):
    """Full order management."""
    st.markdown("## 📦 Manage Orders")
    
    orders = get_all_orders(month_filter)
    
    if not orders:
        st.info("No orders found")
        return
    
    search = st.text_input("🔍 Search", "")
    if search:
        orders = [o for o in orders if search.lower() in o.client_name.lower()]
    
    st.markdown(f"**{len(orders)} orders**")
    
    for order in orders:
        status_icon = "🟢" if order.status == "Done" else "🟡"
        with st.expander(f"{status_icon} INV-{order.invoice_number:04d} | {order.client_name} | ${order.total_aov:.2f}"):
            col1, col2 = st.columns(2)
            
            with col1:
                new_client = st.text_input("Client", order.client_name, key=f"o_client_{order.id}")
                new_flavor = st.text_input("Flavor", order.flavors if order.flavors != 'nan' else '', key=f"o_flavor_{order.id}")
                new_total = st.number_input("Total", value=float(order.total_aov or 0), key=f"o_total_{order.id}")
                new_advance = st.number_input("Advance", value=float(order.advance or 0), key=f"o_adv_{order.id}")
                st.write(f"**Balance: ${new_total - new_advance:.2f}**")
            
            with col2:
                new_delivery = st.date_input("Delivery", 
                    value=order.delivery_date or datetime.now().date(),
                    key=f"o_delivery_{order.id}")
                new_mode = st.selectbox("Mode", ["Pickup", "Delivery"], 
                    index=0 if order.mode == "Pickup" else 1, key=f"o_mode_{order.id}")
                new_source = st.selectbox("Source", ["Insta", "M.place", "Phone", "Walk-in", "Other"],
                    index=["Insta", "M.place", "Phone", "Walk-in", "Other"].index(order.source) if order.source in ["Insta", "M.place", "Phone", "Walk-in", "Other"] else 0,
                    key=f"o_src_{order.id}")
                
                st.markdown(f"**Status:** {order.status}")
                if order.status == 'Done' and order.bal_pay_mode:
                    st.caption(f"Balance paid via: {order.bal_pay_mode}")
            
            new_notes = st.text_area("Notes", order.notes if order.notes != 'nan' else '', key=f"o_notes_{order.id}")
            
            c1, c2, c3 = st.columns(3)
            
            if c1.button("💾 Save", key=f"o_save_{order.id}", use_container_width=True):
                updates = {
                    'client_name': new_client,
                    'flavors': new_flavor,
                    'total_aov': new_total,
                    'advance': new_advance,
                    'balance': new_total - new_advance,
                    'delivery_date': new_delivery,
                    'mode': new_mode,
                    'source': new_source,
                    'notes': new_notes
                }
                success, msg = update_order(order.id, updates)
                st.success(msg) if success else st.error(msg)
                if success:
                    st.rerun()
            
            if c2.button("✅ Complete", key=f"o_comp_{order.id}", use_container_width=True, disabled=order.status == 'Done'):
                st.session_state['completing_order'] = order.id
                st.rerun()
            
            if c3.button("🗑️ Delete", key=f"o_del_{order.id}", use_container_width=True):
                success, msg = delete_order(order.id)
                st.success(msg) if success else st.error(msg)
                if success:
                    st.rerun()


def show_expenses(month_filter):
    """Expense management."""
    st.markdown("## 💸 Manage Expenses")
    
    expenses = get_all_expenses(month_filter)
    
    if not expenses:
        st.info("No expenses found")
        return
    
    total = sum(e.amount or 0 for e in expenses)
    st.markdown(f"**{len(expenses)} expenses | Total: ${total:.2f}**")
    
    for expense in expenses:
        with st.expander(f"#{expense.expense_number} | {expense.expense_name} | ${expense.amount:.2f}"):
            col1, col2 = st.columns(2)
            
            with col1:
                new_name = st.text_input("Name", expense.expense_name, key=f"e_name_{expense.id}")
                new_amount = st.number_input("Amount", value=float(expense.amount or 0), key=f"e_amt_{expense.id}")
            
            with col2:
                new_date = st.date_input("Date", 
                    value=expense.date_of_expense or datetime.now().date(),
                    key=f"e_date_{expense.id}")
                new_pay_mode = st.selectbox("Payment Mode", ["Cash", "Paypal", "Bank MM", "Bank JB"],
                    index=["Cash", "Paypal", "Bank MM", "Bank JB"].index(expense.pay_mode) if expense.pay_mode in ["Cash", "Paypal", "Bank MM", "Bank JB"] else 0,
                    key=f"e_pm_{expense.id}")
            
            new_note = st.text_area("Note", expense.note if expense.note and expense.note != 'nan' else '', key=f"e_note_{expense.id}")
            
            c1, c2 = st.columns(2)
            
            if c1.button("💾 Save", key=f"e_save_{expense.id}", use_container_width=True):
                updates = {
                    'expense_name': new_name,
                    'amount': new_amount,
                    'date_of_expense': new_date,
                    'pay_mode': new_pay_mode,
                    'note': new_note
                }
                success, msg = update_expense(expense.id, updates)
                st.success(msg) if success else st.error(msg)
                if success:
                    st.rerun()
            
            if c2.button("🗑️ Delete", key=f"e_del_{expense.id}", use_container_width=True):
                success, msg = delete_expense(expense.id)
                st.success(msg) if success else st.error(msg)
                if success:
                    st.rerun()


def show_add_forms():
    """Add new orders and expenses."""
    st.markdown("## ➕ Add New")
    
    # Get dynamic options
    flavor_options = get_options('flavor')
    source_options = get_options('source')
    pay_mode_options = get_options('pay_mode')
    
    tab1, tab2 = st.tabs(["🎂 New Order", "💸 New Expense"])
    
    with tab1:
        with st.form("new_order", clear_on_submit=True):
            col1, col2 = st.columns(2)
            
            with col1:
                client_name = st.text_input("Client Name *")
                date_of_order = st.date_input("Order Date", value=datetime.now())
                delivery_date = st.date_input("Delivery Date", value=datetime.now() + timedelta(days=3))
                mode = st.selectbox("Mode", ["Pickup", "Delivery"])
                source = st.selectbox("Source", source_options)
            
            with col2:
                total_aov = st.number_input("Total ($) *", min_value=0.0, step=5.0)
                advance = st.number_input("Advance ($)", min_value=0.0, step=5.0)
                balance = total_aov - advance
                st.metric("Balance Due", f"${balance:.2f}")
                adv_pay_mode = st.selectbox("Advance received in", pay_mode_options)
            
            # Flavor selection with custom option
            flavor_choice = st.selectbox("Select Flavor", ["-- Custom --"] + flavor_options)
            if flavor_choice == "-- Custom --":
                flavors = st.text_input("Enter Custom Flavor")
            else:
                flavors = flavor_choice
            
            notes = st.text_area("Notes")
            
            if st.form_submit_button("✅ Add Order", use_container_width=True):
                if not client_name:
                    st.error("Enter client name")
                elif total_aov <= 0:
                    st.error("Enter total value")
                else:
                    success, msg = add_order({
                        'client_name': client_name,
                        'date_of_order': date_of_order,
                        'delivery_date': delivery_date,
                        'mode': mode,
                        'total_aov': total_aov,
                        'advance': advance,
                        'balance': balance,
                        'adv_pay_mode': adv_pay_mode,
                        'flavors': flavors,
                        'notes': notes,
                        'source': source
                    })
                    if success:
                        st.success(msg)
                        st.balloons()
                    else:
                        st.error(msg)
    
    with tab2:
        with st.form("new_expense", clear_on_submit=True):
            col1, col2 = st.columns(2)
            
            with col1:
                expense_name = st.text_input("Expense Name *")
                date_of_expense = st.date_input("Date", value=datetime.now())
            
            with col2:
                amount = st.number_input("Amount ($) *", min_value=0.0, step=1.0)
                pay_mode = st.selectbox("Paid from", pay_mode_options)
            
            note = st.text_area("Note")
            
            if st.form_submit_button("✅ Add Expense", use_container_width=True):
                if not expense_name:
                    st.error("Enter expense name")
                elif amount <= 0:
                    st.error("Enter amount")
                else:
                    success, msg = add_expense({
                        'expense_name': expense_name,
                        'date_of_expense': date_of_expense,
                        'amount': amount,
                        'pay_mode': pay_mode,
                        'note': note
                    })
                    if success:
                        st.success(msg)
                    else:
                        st.error(msg)


def show_monthly_pnl(month_filter):
    """Monthly P&L view."""
    st.markdown("## 📊 Monthly Profit & Loss")
    
    # If viewing all time, show comparison of all months
    if month_filter == "All Time":
        st.markdown("### All Months Overview")
        
        months = get_available_months()
        
        if not months:
            st.info("No data available")
            return
        
        monthly_data = []
        for m in sorted(months):
            pnl = get_monthly_pnl(m)
            year, month_num = m.split('-')
            month_name = calendar.month_name[int(month_num)]
            
            monthly_data.append({
                'Month': f"{month_name} {year}",
                'month_key': m,
                'Booked': pnl['total_booked'],
                'Received': pnl['total_income'],
                'Expenses': pnl['total_expenses'],
                'Profit': pnl['net_profit'],
                'Orders': pnl['order_count'],
                'Pending': pnl['pending_count']
            })
        
        df = pd.DataFrame(monthly_data)
        
        # Summary chart
        fig = go.Figure()
        fig.add_trace(go.Bar(name='Received', x=df['Month'], y=df['Received'], marker_color='#28a745'))
        fig.add_trace(go.Bar(name='Expenses', x=df['Month'], y=df['Expenses'], marker_color='#dc3545'))
        fig.add_trace(go.Scatter(name='Profit', x=df['Month'], y=df['Profit'], mode='lines+markers', marker_color='#C71585'))
        fig.update_layout(barmode='group', height=400, title="Monthly Performance")
        st.plotly_chart(fig, use_container_width=True)
        
        # Table
        st.dataframe(df[['Month', 'Booked', 'Received', 'Expenses', 'Profit', 'Orders', 'Pending']], 
                    use_container_width=True, hide_index=True)
        
        # Totals
        st.markdown("---")
        st.markdown("### 📈 All Time Totals")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total Booked", f"${df['Booked'].sum():.2f}")
        col2.metric("Total Received", f"${df['Received'].sum():.2f}")
        col3.metric("Total Expenses", f"${df['Expenses'].sum():.2f}")
        col4.metric("Total Profit", f"${df['Profit'].sum():.2f}")
        
    else:
        # Single month view
        year, month_num = month_filter.split('-')
        month_name = calendar.month_name[int(month_num)]
        
        st.markdown(f"### {month_name} {year}")
        
        pnl = get_monthly_pnl(month_filter)
        
        # Key metrics
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.markdown("#### 📒 Revenue")
            st.metric("Total Booked", f"${pnl['total_booked']:.2f}")
            st.metric("Advance Received", f"${pnl['advance_received']:.2f}")
            st.metric("Balance Received", f"${pnl['balance_received']:.2f}")
            st.metric("Total Cash In", f"${pnl['total_income']:.2f}")
        
        with col2:
            st.markdown("#### 💸 Expenses")
            st.metric("Total Expenses", f"${pnl['total_expenses']:.2f}")
            st.markdown("**By Account:**")
            for mode, amt in pnl['expense_by_mode'].items():
                if amt > 0:
                    st.write(f"• {mode}: ${amt:.2f}")
        
        with col3:
            st.markdown("#### 📈 Profit")
            profit_color = "normal" if pnl['net_profit'] >= 0 else "inverse"
            st.metric("Net Profit", f"${pnl['net_profit']:.2f}", delta_color=profit_color)
            st.metric("Pending Balance", f"${pnl['pending_balance']:.2f}")
            st.markdown(f"**Orders:** {pnl['order_count']} ({pnl['done_count']} done, {pnl['pending_count']} pending)")
        
        st.markdown("---")
        
        # Income breakdown by account
        st.markdown("### 💳 Income by Account")
        col1, col2, col3, col4 = st.columns(4)
        
        for (label, key), col in zip([("Cash", "Cash"), ("PayPal", "Paypal"), ("Bank MM", "Bank MM"), ("Bank JB", "Bank JB")],
                                      [col1, col2, col3, col4]):
            with col:
                income = pnl['income_by_mode'].get(key, 0)
                expense = pnl['expense_by_mode'].get(key, 0)
                st.metric(label, f"${income:.2f}", f"-${expense:.2f} expenses")
        
        # Reconciliation
        st.markdown("---")
        recon = get_reconciliation_status(month_filter)
        
        if recon['is_balanced']:
            st.success("✅ Books are balanced!")
        else:
            st.warning(f"⚠️ {len(recon['issues'])} reconciliation issue(s)")
            for issue in recon['issues']:
                st.write(issue)


def show_invoices(month_filter):
    """Invoice center."""
    st.markdown("## 🧾 Invoices")
    
    orders = get_all_orders(month_filter)
    
    if not orders:
        st.info("No orders found")
        return
    
    search = st.text_input("🔍 Search", "")
    if search:
        orders = [o for o in orders if search.lower() in o.client_name.lower() or search in str(o.invoice_number)]
    
    for order in orders[:20]:
        col1, col2, col3, col4, col5 = st.columns([1, 2, 2, 1, 1])
        
        col1.write(f"**INV-{order.invoice_number:04d}**")
        col2.write(order.client_name)
        col3.write(order.flavors[:25] + "..." if order.flavors and len(order.flavors) > 25 else (order.flavors if order.flavors and order.flavors != 'nan' else "-"))
        col4.write(f"${order.total_aov:.2f}")
        
        if col5.button("📄", key=f"inv_{order.id}"):
            pdf_path = generate_invoice(order)
            with open(pdf_path, "rb") as f:
                st.download_button("⬇️ Download", f.read(), f"INV-{order.invoice_number:04d}.pdf", "application/pdf", key=f"dl_{order.id}")


def show_settings():
    """Settings page."""
    st.markdown("## ⚙️ Settings")
    
    tab1, tab2, tab3 = st.tabs(["📥 Import/Export", "🎨 Customize Options", "⚠️ Danger Zone"])
    
    with tab1:
        st.markdown("### 📥 Import Data")
        
        uploaded_files = st.file_uploader("Upload Excel file(s)", type=['xlsx'], accept_multiple_files=True)
        clear_existing = st.checkbox("Clear existing data before import")
        
        if uploaded_files and st.button("🚀 Import"):
            for idx, f in enumerate(uploaded_files):
                temp_path = APP_DIR / f"temp_{idx}.xlsx"
                with open(temp_path, 'wb') as tf:
                    tf.write(f.getvalue())
                
                success, msg = import_excel_data(temp_path, clear_existing=(clear_existing and idx == 0))
                st.success(f"✓ {f.name}") if success else st.error(f"✗ {f.name}: {msg}")
                os.remove(temp_path)
            
            st.rerun()
        
        st.markdown("---")
        st.markdown("### 💾 Backup")
        
        col1, col2 = st.columns(2)
        
        if col1.button("📥 Download Database", use_container_width=True):
            if DB_PATH.exists():
                with open(DB_PATH, 'rb') as f:
                    st.download_button("⬇️ Click to Download", f.read(), 
                                      f"bakery_{datetime.now().strftime('%Y%m%d')}.db", "application/octet-stream")
        
        if col2.button("📁 Backup to Desktop", use_container_width=True):
            success, path = backup_database()
            st.success(f"Saved to: {path}") if success else st.error(path)
        
        st.markdown("---")
        st.markdown("### 📊 Database Info")
        
        session = Session()
        st.write(f"Orders: {session.query(Order).count()}")
        st.write(f"Expenses: {session.query(Expense).count()}")
        st.write(f"Cash Flow Entries: {session.query(CashFlow).count()}")
        session.close()
    
    with tab2:
        st.markdown("### 🎨 Customize Dropdown Options")
        st.markdown("Add or remove options for Flavors, Sources, and Payment Modes")
        
        option_tab1, option_tab2, option_tab3 = st.tabs(["🎂 Flavors", "📱 Sources", "💳 Payment Modes"])
        
        with option_tab1:
            st.markdown("#### Current Flavors")
            flavors = get_options('flavor')
            
            # Display current flavors with remove button
            for i, flavor in enumerate(flavors):
                col1, col2 = st.columns([4, 1])
                col1.write(flavor)
                if col2.button("🗑️", key=f"rm_flavor_{i}"):
                    success, msg = remove_option('flavor', flavor)
                    if success:
                        st.rerun()
            
            # Add new flavor
            st.markdown("---")
            col1, col2 = st.columns([3, 1])
            new_flavor = col1.text_input("New Flavor", key="new_flavor_input", placeholder="e.g., Strawberry Cheesecake")
            if col2.button("➕ Add", key="add_flavor_btn"):
                if new_flavor:
                    success, msg = add_option('flavor', new_flavor)
                    if success:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
        
        with option_tab2:
            st.markdown("#### Current Sources")
            sources = get_options('source')
            
            for i, source in enumerate(sources):
                col1, col2 = st.columns([4, 1])
                col1.write(source)
                if col2.button("🗑️", key=f"rm_source_{i}"):
                    success, msg = remove_option('source', source)
                    if success:
                        st.rerun()
            
            st.markdown("---")
            col1, col2 = st.columns([3, 1])
            new_source = col1.text_input("New Source", key="new_source_input", placeholder="e.g., TikTok")
            if col2.button("➕ Add", key="add_source_btn"):
                if new_source:
                    success, msg = add_option('source', new_source)
                    if success:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
        
        with option_tab3:
            st.markdown("#### Current Payment Modes")
            pay_modes = get_options('pay_mode')
            
            for i, pm in enumerate(pay_modes):
                col1, col2 = st.columns([4, 1])
                col1.write(pm)
                if col2.button("🗑️", key=f"rm_pm_{i}"):
                    success, msg = remove_option('pay_mode', pm)
                    if success:
                        st.rerun()
            
            st.markdown("---")
            col1, col2 = st.columns([3, 1])
            new_pm = col1.text_input("New Payment Mode", key="new_pm_input", placeholder="e.g., Venmo")
            if col2.button("➕ Add", key="add_pm_btn"):
                if new_pm:
                    success, msg = add_option('pay_mode', new_pm)
                    if success:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
    
    with tab3:
        st.markdown("### ⚠️ Danger Zone")
        
        if st.checkbox("I want to delete all data"):
            if st.button("🗑️ DELETE ALL", type="primary"):
                session = Session()
                session.query(Order).delete()
                session.query(Expense).delete()
                session.query(CashFlow).delete()
                session.commit()
                session.close()
                if IMPORT_FLAG.exists():
                    IMPORT_FLAG.unlink()
                st.success("All data deleted")
                st.rerun()
        
        st.markdown("---")
        
        if st.checkbox("Reset dropdown options to defaults"):
            if st.button("🔄 Reset Options"):
                session = Session()
                session.query(CustomOption).delete()
                session.commit()
                session.close()
                init_default_options()
                st.success("Options reset to defaults")
                st.rerun()


if __name__ == "__main__":
    main()
