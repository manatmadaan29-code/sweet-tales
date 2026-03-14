# 🧁 Atelier Sweet Tales - Bakery Management System

A beautiful, permanent desktop application for managing your bakery's orders, expenses, and invoices.

---

## ✨ Features

- **📅 Morning Alert Dashboard** - See orders due tomorrow at a glance
- **💰 Financial Tracker** - Live totals for Cash, PayPal, Bank MM, and Bank JB
- **📝 Smart Forms** - Easy entry for new orders (with auto-calculating balance) and expenses
- **🧾 Branded Invoice Engine** - Generate professional PDF invoices with your logo
- **📊 Analytics** - Visual charts for top flavors and revenue vs. expenses
- **💾 Permanent Storage** - All data saved to a local SQLite database

---

## 🚀 Quick Start Guide

### Step 1: Install Python

If you don't have Python installed:

**Windows:**
1. Go to https://www.python.org/downloads/
2. Download Python 3.10 or newer
3. Run the installer
4. ⚠️ **IMPORTANT:** Check the box "Add Python to PATH" during installation

**Mac:**
1. Go to https://www.python.org/downloads/
2. Download Python 3.10 or newer
3. Run the installer

### Step 2: Set Up the App

1. **Create a folder** for your bakery app (e.g., `SweetTales` on your Desktop)

2. **Copy these files** into that folder:
   - `app.py`
   - `requirements.txt`
   - Your logo file (rename it to `logo.png`)
   - Your Excel data file (optional - you can import it through the app)

3. **Open Terminal/Command Prompt:**
   - **Windows:** Press `Win + R`, type `cmd`, press Enter
   - **Mac:** Press `Cmd + Space`, type `Terminal`, press Enter

4. **Navigate to your app folder:**
   ```
   cd Desktop/SweetTales
   ```
   (adjust the path based on where you created your folder)

5. **Install the required packages:**
   ```
   pip install -r requirements.txt
   ```

### Step 3: Run the App

In the same Terminal/Command Prompt window, type:
```
streamlit run app.py
```

Your default web browser will automatically open with the app! 🎉

---

## 📥 One-Time Data Import

The first time you run the app:

1. Look for the **"📥 Data Import"** section in the left sidebar
2. Click **"Upload Excel file"** and select your `Sweet-Tales_February_26.xlsx` file
3. Click **"🚀 Import Data"**
4. Your data will be migrated to the local database!

**After the initial import:**
- The app will **only** use the SQLite database (`bakery_data.db`)
- New orders and expenses are saved **permanently** to this database
- Your original Excel file is no longer needed (keep it as a backup!)

---

## 💾 How Data Persistence Works

Your data is stored in a file called `bakery_data.db` in the same folder as the app. Here's what this means:

✅ **Your data is PERMANENT** - It stays even after you close the app  
✅ **No internet required** - Everything is stored locally on your computer  
✅ **Automatic saving** - Every order and expense is saved immediately  
✅ **Backup-friendly** - Just copy `bakery_data.db` to back up all your data  

**To backup your data:**
Simply copy the `bakery_data.db` file to a safe location (USB drive, cloud storage, etc.)

**To restore from backup:**
Replace the `bakery_data.db` file with your backup copy.

---

## 🖥️ Using the App

### 🏠 Dashboard
- View orders due tomorrow (Morning Alert)
- See financial balances across all payment methods
- Quick view of pending orders and statistics

### ➕ Add Order/Expense
- **New Order Tab:** Enter customer details, auto-calculates balance
- **New Expense Tab:** Record business expenses

### 📊 Analytics
- **Top Flavors:** See your most popular cake flavors
- **Revenue vs Expenses:** Monthly financial comparison
- **Order Sources:** Where your orders come from (Instagram, Marketplace, etc.)
- **Order Status:** Pending vs completed orders breakdown

### 🧾 Invoice Center
- Search and filter all orders
- Generate branded PDF invoices with one click
- Download invoices instantly

---

## 🎨 Customizing Your Logo

To use your bakery logo on invoices:

1. Save your logo as `logo.png`
2. Place it in the same folder as `app.py`
3. The logo will automatically appear on invoices and in the sidebar!

---

## ❓ Troubleshooting

### "Python not found" error
- Make sure Python is installed and added to PATH
- Try running `python3` instead of `python`

### "Module not found" error
- Run `pip install -r requirements.txt` again
- Make sure you're in the correct folder

### App won't start
- Check that all files are in the same folder
- Make sure no other app is using port 8501
- Try running: `streamlit run app.py --server.port 8502`

### Data not saving
- Make sure you have write permissions in the folder
- Check if `bakery_data.db` file exists (it's created automatically)

---

## 📁 File Structure

After setup, your folder should look like:
```
SweetTales/
├── app.py              # The main application
├── requirements.txt    # Python packages list
├── logo.png           # Your bakery logo
├── bakery_data.db     # Database (created automatically)
└── .data_imported     # Import flag (created automatically)
```

---

## 🆘 Need Help?

If you run into any issues:
1. Make sure all files are in the same folder
2. Check that Python and pip are properly installed
3. Try closing and reopening Terminal/Command Prompt
4. Re-run the installation commands

---

Made with 💖 for Atelier Sweet Tales

*"Our soul goes into the design, Heart goes into the batter"*
