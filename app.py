
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    session,
    flash
)
from io import BytesIO

from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl import Workbook


import csv
from flask import Response

from xml.sax.saxutils import escape
from flask import send_file
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from db import get_connection
from datetime import timedelta
from datetime import date

from flask import Flask, render_template
from flask import send_file
from reportlab.pdfgen import canvas
import io

app = Flask(__name__)
app.secret_key = "retailshop123"
SHOP_NAME = "Nez Retail Shop"
SHOP_ADDRESS = "Madurai, Tamil Nadu"
SHOP_PHONE = "+91 63814 10412"
SHOP_GSTIN = ""  # leave empty if not registered

@app.route('/', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        username = request.form['username']
        password = request.form['password']

        conn = get_connection()
        cur = conn.cursor()

        cur.execute("""
            SELECT *
            FROM admins
            WHERE username=%s
            AND password=%s
        """,
        (username, password))

        admin = cur.fetchone()

        cur.close()
        conn.close()

        if admin:

            session['user'] = username
            session['role'] = admin[3]
            print("ROLE =", session['role'])


            return redirect('/dashboard')

        else:
             return render_template(
        'login.html',
        error='Invalid username or password'
    )

    return render_template('login.html')
@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
     return redirect('/')

    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
    SELECT COUNT(*)
    FROM sales
    """)

    total_sales = cur.fetchone()[0]
    cur.execute("""
    SELECT COALESCE(SUM(total_amount),0)
    FROM sales
    """)

    total_revenue = cur.fetchone()[0]
    cur.execute("""
          SELECT COALESCE(SUM(total_amount),0)
          FROM sales
          WHERE DATE_TRUNC('month', sale_date)
          =
         DATE_TRUNC('month', CURRENT_DATE)
         """)

    monthly_revenue = cur.fetchone()[0]

    cur.execute("""
    SELECT COUNT(*)
    FROM sales
    WHERE DATE(sale_date)=CURRENT_DATE
    """)

    today_sales = cur.fetchone()[0]
    
    # Total Products
    cur.execute("SELECT COUNT(*) FROM products")
    total_products = cur.fetchone()[0]
    # Healthy Products
    cur.execute("""
        SELECT COUNT(*)
        FROM products
        WHERE stock > 50
        """)

    healthy_products = cur.fetchone()[0]
 

    # Total Stock
    cur.execute("SELECT SUM(stock) FROM products")
    total_stock = cur.fetchone()[0]

    # Low Stock Items
    cur.execute("SELECT COUNT(*) FROM products WHERE stock < 50")
    low_stock = cur.fetchone()[0]
    # Out Of Stock Products
    cur.execute("""
        SELECT COUNT(*)
        FROM products
        WHERE stock = 0
        """)

    out_of_stock = cur.fetchone()[0]
    cur.execute("""
        SELECT product_name, stock
        FROM products
        WHERE stock <= 50
        ORDER BY stock
        """)

    low_stock_products = cur.fetchall()

    cur.execute("""
    SELECT
    p.product_name,
    SUM(s.quantity) AS total_qty

    FROM sales s

    JOIN products p
    ON s.product_id = p.id

   GROUP BY p.product_name

   ORDER BY total_qty DESC

   LIMIT 1
   """)

    top_product = cur.fetchone()


    cur.execute("""
    SELECT
    customer_name,
    p.product_name,
    s.total_amount,
    s.sale_date

    FROM sales s

    JOIN products p
    ON s.product_id = p.id

    ORDER BY s.id DESC

    LIMIT 5
    """)

    recent_sales = cur.fetchall()
    formatted_recent_sales = []

    for sale in recent_sales:

        formatted_recent_sales.append(

        (
            sale[0],   # customer
            sale[1],   # product
            sale[2],   # amount

            (sale[3] + timedelta(hours=5, minutes=30))
            .strftime('%I:%M %p')

        )

    )


    cur.close()
    conn.close()

    return render_template(
        'dashboard.html',
        total_products=total_products,
        healthy_products=healthy_products,
        total_stock=total_stock,
        low_stock=low_stock,
        out_of_stock=out_of_stock,
        total_sales=total_sales,
        low_stock_products=low_stock_products,
        total_revenue=total_revenue,
        today_sales=today_sales,
        top_product=top_product,
        recent_sales=formatted_recent_sales,
        monthly_revenue=monthly_revenue,
        
        
    )
@app.route('/products')
def products():

    search = request.args.get('search', '')

    conn = get_connection()
    cur = conn.cursor()

    if search:

        cur.execute("""
            SELECT *
            FROM products
            WHERE product_name ILIKE %s
            ORDER BY id
        """, ('%' + search + '%',))

    else:

        cur.execute("""
            SELECT *
            FROM products
            ORDER BY id
        """)

    products = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        'products.html',
        products=products
    )

@app.route('/add_product', methods=['GET', 'POST'])
def add_product():

    if session.get('role') != 'admin':
        flash("Access Denied", "danger")
        return redirect('/products')

    if request.method == 'POST':

        product_name = request.form['product_name'].strip()
        category = request.form['category'].strip()
        price = request.form['price']
        stock = request.form['stock']
        barcode = request.form.get('barcode', '').strip() or None

        conn = get_connection()
        cur = conn.cursor()

        try:
            cur.execute("""
                INSERT INTO products
                (product_name, category, price, stock, barcode)
                VALUES (%s, %s, %s, %s, %s)
            """,
            (product_name, category, price, stock, barcode))

            conn.commit()

            flash("Product added successfully.", "success")
            return redirect('/products')

        except Exception:
            conn.rollback()
            flash("Could not add product. That barcode may already be used by another product.", "danger")
            return redirect('/add_product')

        finally:
            cur.close()
            conn.close()

    return render_template('add_product.html')

@app.route('/delete_product/<int:id>')
def delete_product(id):

    if session.get('role') != 'admin':

        flash(
          "Access Denied",
          "danger"
    )

        return redirect('/products')

    conn = get_connection()
    cur = conn.cursor()

    try:

        cur.execute(
            "DELETE FROM products WHERE id=%s",
            (id,)
        )

        conn.commit()

        flash(
            "✅ Product deleted successfully.",
            "success"
        )

    except Exception:

        conn.rollback()

        flash(
            "⚠ Cannot delete this product because sales history exists.",
            "danger"
        )

    finally:

        cur.close()
        conn.close()

    return redirect('/products')

@app.route('/edit_product/<int:id>',
           methods=['GET','POST'])
def edit_product(id):

    if session.get('role') != 'admin':

      flash(
            "Access Denied",
            "danger"
    )

      return redirect('/products')

    conn = get_connection()
    cur = conn.cursor()

    if request.method == 'POST':

        product_name = request.form['product_name']
        category = request.form['category']
        price = request.form['price']
        stock = request.form['stock']

        cur.execute("""
            UPDATE products
            SET product_name=%s,
                category=%s,
                price=%s,
                stock=%s
            WHERE id=%s
        """,
        (
            product_name,
            category,
            price,
            stock,
            id
        ))

        conn.commit()

        cur.close()
        conn.close()

        return redirect('/products')

    cur.execute(
        "SELECT * FROM products WHERE id=%s",
        (id,)
    )

    product = cur.fetchone()

    cur.close()
    conn.close()

    return render_template(
        'edit_product.html',
        product=product
    )
@app.route('/billing', methods=['GET', 'POST'])
def billing():

    conn = get_connection()
    cur = conn.cursor()

    if request.method == 'POST':

        product_id = request.form['product_id']
        quantity = int(request.form['quantity'])
        customer_name = request.form['customer_name']
        phone = request.form.get('phone', '')

        # Get product details
        cur.execute("""
            SELECT product_name, price, stock
            FROM products
            WHERE id = %s
        """, (product_id,))

        product = cur.fetchone()

        product_name = product[0]
        price = product[1]
        stock = product[2]

        # Check stock
        if quantity > stock:
            return "Not enough stock available!"

        total_amount = price * quantity

        cur.execute("""
          SELECT id
          FROM customers
          WHERE customer_name = %s
          """,
         (customer_name,))
        existing_customer = cur.fetchone()
        if not existing_customer:

         cur.execute("""
         INSERT INTO customers
        (
        customer_name,
        phone
       )

       VALUES
      (
        %s,
        %s
      )
    """,
     (
        customer_name,
        phone,
     ))

        # Save sale
        cur.execute("""
    INSERT INTO sales
    (
        customer_name,
        product_id,
        quantity,
        total_amount
    )

    VALUES (%s,%s,%s,%s)

    RETURNING id
""",
(
    customer_name,
    product_id,
    quantity,
    total_amount
))
        sale_id = cur.fetchone()[0]
        print("SALE ID =", sale_id)
        # Reduce stock
        cur.execute("""
            UPDATE products
            SET stock = stock - %s
            WHERE id = %s
        """,
        (quantity, product_id))

        conn.commit()

        cur.close()
        conn.close()

        return render_template(
             'bill_success.html',
             customer_name=customer_name,
             product_name=product_name,
             quantity=quantity,
             total_amount=total_amount,
             sale_id=sale_id,
)

    # Load products
    cur.execute("""
        SELECT id, product_name
        FROM products
        ORDER BY product_name
    """)

    products = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        'billing.html',
        products=products
    )
@app.route('/sales_history')
def sales_history():

    conn = get_connection()
    cur = conn.cursor()
    selected_date = request.args.get('sale_date')
    if not selected_date:

     selected_date = date.today().isoformat()

    cur.execute("""
       SELECT
       s.id,
       s.customer_name,
       p.product_name,
       s.quantity,
       s.total_amount,
       s.sale_date

       FROM sales s

       JOIN products p
       ON s.product_id = p.id

       WHERE DATE(s.sale_date) = %s

      ORDER BY s.id DESC
      """,
    (selected_date,))
    sales = cur.fetchall()

    formatted_sales = []

    for sale in sales:

        formatted_sales.append(
            (
                sale[0],
                sale[1],
                sale[2],
                sale[3],
                sale[4],
                (sale[5] +timedelta(hours=5, minutes=30))
                .strftime('%d-%m-%Y %I:%M %p')
            )
        )

    cur.close()
    conn.close()

    return render_template(
        'sales_history.html',
        sales=formatted_sales,
        selected_date=selected_date
    )
@app.route('/logout')
def logout():

    session.pop('user', None)

    return redirect('/')

@app.route('/low_stock')
def low_stock():

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT id , product_name,
               stock
        FROM products
        WHERE stock <= 50
        ORDER BY stock ASC
    """)

    products = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        'low_stock.html',
        products=products
    )

@app.route('/restock/<int:id>', methods=['GET', 'POST'])
def restock(id):

    conn = get_connection()
    cur = conn.cursor()

    if request.method == 'POST':

        quantity = int(request.form['quantity'])
        print("RESTOCK QTY =", quantity)

        cur.execute("""
            UPDATE products
            SET stock = stock + %s
            WHERE id = %s
        """,
        (quantity, id))
        print("PRODUCT ID =", id)

        conn.commit()
        cur.execute("""
            SELECT stock
            FROM products
            WHERE id=%s
            """,
            (id,))

        print("NEW STOCK =", cur.fetchone())

        cur.close()
        conn.close()

        flash(
            "✅ Stock updated successfully.",
            "success"
        )

        return redirect('/low_stock')

    cur.execute("""
    SELECT id,
           product_name,
           stock
    FROM products
    WHERE id = %s
""",
(id,))

    product = cur.fetchone()

    cur.close()
    conn.close()

    return render_template(
        'restock.html',
        product=product,
        product_id=id
    )
@app.route('/sales_report', methods=['POST'])
def sales_report():

    start_date = request.form['start_date']
    end_date = request.form['end_date']

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            COALESCE(SUM(total_amount),0),
            COUNT(*),
            COALESCE(SUM(quantity),0)
        FROM sales
        WHERE DATE(sale_date)
        BETWEEN %s AND %s
    """,
    (start_date, end_date))

    report = cur.fetchone()

    cur.execute("""
        SELECT
        p.product_name,
       SUM(s.quantity) as total_sold
       FROM sales s
       JOIN products p
       ON s.product_id = p.id
       WHERE DATE(s.sale_date)
      BETWEEN %s AND %s
     GROUP BY p.product_name
     ORDER BY total_sold DESC
     LIMIT 5
     """,
    (start_date, end_date))

    top_products = cur.fetchall()

    cur.execute("""
SELECT
    customer_name,
    SUM(total_amount) as total_spent
FROM sales
WHERE DATE(sale_date)
BETWEEN %s AND %s
AND customer_name IS NOT NULL
AND customer_name <> ''
GROUP BY customer_name
ORDER BY total_spent DESC
LIMIT 1
""",
(start_date, end_date))
    best_customer = cur.fetchone()
    print("BEST CUSTOMER =", best_customer)

    customer_name = "No Customer"
    customer_amount = 0

    if best_customer:

       customer_name = best_customer[0]
       customer_amount = best_customer[1]
    

    

    revenue = report[0]
    total_bills = report[1]
    products_sold = report[2]

    if total_bills > 0:
     average_bill = revenue / total_bills
    else:
     average_bill = 0
     
     

    cur.close()
    conn.close()

    return render_template(
        "sales_report.html",
        revenue=revenue,
        total_bills=total_bills,
        top_products=top_products,
        products_sold=products_sold,
        start_date=start_date,
        end_date=end_date,
        average_bill=round(average_bill, 2),
        customer_name=customer_name,
        customer_amount=customer_amount
    )
def get_shop_settings():
    """Read the shop details from the Settings table.
    Falls back to the constants at the top of app.py if the row is missing."""

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT shop_name, address, phone, email
        FROM shop_settings
        WHERE id = 1
    """)

    row = cur.fetchone()

    cur.close()
    conn.close()

    if row:
        return {
            "name": row[0] or SHOP_NAME,
            "address": row[1] or SHOP_ADDRESS,
            "phone": row[2] or SHOP_PHONE,
            "email": row[3] or "",
        }

    return {
        "name": SHOP_NAME,
        "address": SHOP_ADDRESS,
        "phone": SHOP_PHONE,
        "email": "",
    }

@app.route('/invoice/<int:sale_id>')
def invoice(sale_id):

    if 'user' not in session:
        return redirect('/')

    # Sale details
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT s.id, s.customer_name, p.product_name,
               s.quantity, s.total_amount, s.sale_date
        FROM sales s
        JOIN products p ON s.product_id = p.id
        WHERE s.id = %s
    """, (sale_id,))

    sale = cur.fetchone()

    cur.close()
    conn.close()

    if not sale:
        return "Invoice not found", 404

    # Shop details from the Settings page
    shop = get_shop_settings()

    sid, customer, product, qty, total, sale_date = sale
    sale_date_ist = sale_date + timedelta(hours=5, minutes=30)
    unit_price = float(total) / qty if qty else 0

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=20*mm, rightMargin=20*mm,
        topMargin=18*mm, bottomMargin=18*mm,
        title=f"Invoice {sid:05d}",
    )

    styles = getSampleStyleSheet()
    title = ParagraphStyle('title', parent=styles['Title'],
                           fontSize=22, textColor=colors.HexColor('#0f172a'), spaceAfter=2)
    small = ParagraphStyle('small', parent=styles['Normal'],
                           fontSize=9, textColor=colors.HexColor('#64748b'), leading=12)
    label = ParagraphStyle('label', parent=styles['Normal'],
                           fontSize=9, textColor=colors.HexColor('#64748b'))
    value = ParagraphStyle('value', parent=styles['Normal'],
                           fontSize=11, textColor=colors.HexColor('#0f172a'), leading=14)

    story = []

    # Shop header (from Settings)
    story.append(Paragraph(escape(shop["name"]), title))
    if shop["address"]:
        story.append(Paragraph(escape(shop["address"]), small))
    if shop["phone"]:
        story.append(Paragraph(f"Phone: {escape(shop['phone'])}", small))
    if shop["email"]:
        story.append(Paragraph(f"Email: {escape(shop['email'])}", small))
    if SHOP_GSTIN:
        story.append(Paragraph(f"GSTIN: {escape(SHOP_GSTIN)}", small))

    story.append(Spacer(1, 6*mm))
    story.append(HRFlowable(width="100%", color=colors.HexColor('#e2e8f0'), thickness=1))
    story.append(Spacer(1, 6*mm))

    # Invoice number, date, and customer
    meta = Table([
        [Paragraph("INVOICE NO", label), Paragraph("DATE", label)],
        [Paragraph(f"#{sid:05d}", value),
         Paragraph(sale_date_ist.strftime('%d-%m-%Y %I:%M %p'), value)],
        [Paragraph("BILL TO", label), Paragraph("", label)],
        [Paragraph(escape(customer or "Walk-in Customer"), value), Paragraph("", label)],
    ], colWidths=[85*mm, 85*mm])

    meta.setStyle(TableStyle([
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    story.append(meta)
    story.append(Spacer(1, 10*mm))

    # Items table
    items = [
        ["Item", "Qty", "Rate", "Amount"],
        [escape(product), str(qty), f"Rs. {unit_price:.2f}", f"Rs. {float(total):.2f}"],
    ]

    table = Table(items, colWidths=[90*mm, 25*mm, 30*mm, 30*mm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LINEBELOW', (0, 1), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ]))
    story.append(table)
    story.append(Spacer(1, 6*mm))

    # Grand total
    total_table = Table([
        ["Grand Total", f"Rs. {float(total):.2f}"]
    ], colWidths=[120*mm, 60*mm])

    total_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 13),
        ('TEXTCOLOR', (1, 0), (1, 0), colors.HexColor('#059669')),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(total_table)
    story.append(Spacer(1, 16*mm))

    # Footer
    story.append(HRFlowable(width="100%", color=colors.HexColor('#e2e8f0'), thickness=1))
    story.append(Spacer(1, 4*mm))
    story.append(Paragraph("Thank you for your purchase!", small))

    doc.build(story)
    buffer.seek(0)

    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'invoice_{sid}.pdf'
    )
@app.route('/settings', methods=['GET', 'POST'])
def settings():

    # Must be logged in
    if 'user' not in session:
        return redirect('/')

    # Must be admin
    if session.get('role') != 'admin':
        flash("Access Denied", "danger")
        return redirect('/dashboard')

    conn = get_connection()
    cur = conn.cursor()

    # Make sure the settings row exists before we read or update it
    cur.execute("SELECT id FROM shop_settings WHERE id = 1")
    if not cur.fetchone():
        cur.execute("""
            INSERT INTO shop_settings (id, shop_name, address, phone, email)
            VALUES (1, '', '', '', '')
        """)
        conn.commit()

    if request.method == 'POST':

        shop_name = request.form.get('shop_name', '').strip()
        address = request.form.get('address', '').strip()
        phone = request.form.get('phone', '').strip()
        email = request.form.get('email', '').strip()

        cur.execute("""
            UPDATE shop_settings
            SET shop_name = %s,
                address = %s,
                phone = %s,
                email = %s
            WHERE id = 1
        """, (shop_name, address, phone, email))

        conn.commit()

        cur.close()
        conn.close()

        flash("✅ Settings Updated", "success")
        return redirect('/settings')

    cur.execute("""
        SELECT id, shop_name, address, phone, email
        FROM shop_settings
        WHERE id = 1
    """)

    settings = cur.fetchone()

    cur.close()
    conn.close()

    return render_template(
        'settings.html',
        settings=settings
    )

@app.route('/export_products_excel')
def export_products_excel():

    if 'user' not in session:
        return redirect('/')

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            id,
            product_name,
            category,
            price,
            stock
        FROM products
        ORDER BY id
    """)

    products = cur.fetchall()

    cur.close()
    conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "Products"

    # Report title
    ws['A1'] = "Retail Shop Management System"
    ws['A1'].font = Font(bold=True, size=16)

    # Headers
    headers = ["ID", "Product Name", "Category", "Price", "Stock"]

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col_num)
        cell.value = header
        cell.font = Font(bold=True)
        cell.fill = PatternFill(
            start_color="FFD966",
            end_color="FFD966",
            fill_type="solid"
        )

    # Product data
    row_num = 4

    for product in products:
        for col_num, value in enumerate(product, 1):
            ws.cell(row=row_num, column=col_num, value=value)
        row_num += 1

    # Auto width, measured from the header row down so the title
    # in A1 doesn't widen the first column
    for column in ws.iter_cols(min_row=3):

        max_length = 0
        column_letter = get_column_letter(column[0].column)

        for cell in column:
            if cell.value is not None:
                max_length = max(max_length, len(str(cell.value)))

        ws.column_dimensions[column_letter].width = max_length + 2

    # Save to memory instead of disk, so concurrent exports don't clash
    output = BytesIO()
    wb.save(output)
    output.seek(0)

    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='Products_Report.xlsx'
    )

@app.route('/export_sales_excel')
def export_sales_excel():

    if 'user' not in session:
        return redirect('/')

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            s.id,
            s.customer_name,
            p.product_name,
            s.quantity,
            s.total_amount,
            s.sale_date
        FROM sales s
        JOIN products p
        ON s.product_id = p.id
        ORDER BY s.id DESC
    """)

    sales = cur.fetchall()

    cur.close()
    conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "Sales Report"

    # Report title
    ws['A1'] = "Retail Shop Management System"
    ws['A1'].font = Font(bold=True, size=16)

    # Headers
    headers = ["Sale ID", "Customer", "Product", "Quantity", "Amount", "Date"]

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col_num)
        cell.value = header
        cell.font = Font(bold=True)
        cell.fill = PatternFill(
            start_color="92D050",
            end_color="92D050",
            fill_type="solid"
        )

    # Sales data (converted to IST, same as Sales History)
    row_num = 4

    for sale in sales:
        sale_date = sale[5]
        if sale_date:
            sale_date = (sale_date + timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y %I:%M %p')
        else:
            sale_date = ""

        ws.cell(row=row_num, column=1, value=sale[0])
        ws.cell(row=row_num, column=2, value=sale[1] or "Walk-in Customer")
        ws.cell(row=row_num, column=3, value=sale[2])
        ws.cell(row=row_num, column=4, value=sale[3])
        ws.cell(row=row_num, column=5, value=float(sale[4]))
        ws.cell(row=row_num, column=6, value=sale_date)
        row_num += 1

    # Auto width, measured from the header row down
    for column in ws.iter_cols(min_row=3):

        max_length = 0
        column_letter = get_column_letter(column[0].column)

        for cell in column:
            if cell.value is not None:
                max_length = max(max_length, len(str(cell.value)))

        ws.column_dimensions[column_letter].width = max_length + 3

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='Sales_Report.xlsx'
    )
@app.route('/report_pdf/<start_date>/<end_date>')
def report_pdf(start_date, end_date):

    if 'user' not in session:
        return redirect('/')

    from datetime import datetime as dt

    conn = get_connection()
    cur = conn.cursor()

    # Summary totals
    cur.execute("""
        SELECT
            COALESCE(SUM(total_amount), 0),
            COUNT(*),
            COALESCE(SUM(quantity), 0)
        FROM sales
        WHERE DATE(sale_date) BETWEEN %s AND %s
    """, (start_date, end_date))
    revenue, total_bills, products_sold = cur.fetchone()

    # Top 5 products
    cur.execute("""
        SELECT p.product_name, SUM(s.quantity) AS total_sold
        FROM sales s
        JOIN products p ON s.product_id = p.id
        WHERE DATE(s.sale_date) BETWEEN %s AND %s
        GROUP BY p.product_name
        ORDER BY total_sold DESC
        LIMIT 5
    """, (start_date, end_date))
    top_products = cur.fetchall()

    # Best customer
    cur.execute("""
        SELECT customer_name, SUM(total_amount) AS total_spent
        FROM sales
        WHERE DATE(sale_date) BETWEEN %s AND %s
          AND customer_name IS NOT NULL
          AND customer_name <> ''
        GROUP BY customer_name
        ORDER BY total_spent DESC
        LIMIT 1
    """, (start_date, end_date))
    best_customer = cur.fetchone()

    cur.close()
    conn.close()

    average_bill = float(revenue) / total_bills if total_bills else 0

    def fmt_date(value):
        try:
            return dt.strptime(value, '%Y-%m-%d').strftime('%d %b %Y')
        except ValueError:
            return value

    period = f"{fmt_date(start_date)} to {fmt_date(end_date)}"
    generated = (dt.utcnow() + timedelta(hours=5, minutes=30)).strftime('%d %b %Y, %I:%M %p')

    # Styles
    styles = getSampleStyleSheet()
    title = ParagraphStyle('rtitle', parent=styles['Title'],
                           fontSize=22, leading=26,
                           textColor=colors.HexColor('#0f172a'), spaceAfter=2)
    shop = ParagraphStyle('rshop', parent=styles['Normal'],
                          fontSize=11, textColor=colors.HexColor('#0f172a'),
                          fontName='Helvetica-Bold')
    muted = ParagraphStyle('rmuted', parent=styles['Normal'],
                           fontSize=9, leading=12, textColor=colors.HexColor('#64748b'))
    section = ParagraphStyle('rsection', parent=styles['Normal'],
                             fontSize=12, fontName='Helvetica-Bold',
                             textColor=colors.HexColor('#0f172a'), spaceBefore=12, spaceAfter=6)
    stat_label = ParagraphStyle('rlabel', parent=styles['Normal'],
                                fontSize=8, textColor=colors.HexColor('#64748b'))
    stat_value = ParagraphStyle('rvalue', parent=styles['Normal'],
                                fontSize=15, leading=18, fontName='Helvetica-Bold',
                                textColor=colors.HexColor('#0f172a'))

    story = []

    # Header
    story.append(Paragraph(escape(SHOP_NAME), shop))
    story.append(Paragraph(escape(SHOP_ADDRESS), muted))
    story.append(Paragraph(f"Phone: {escape(SHOP_PHONE)}", muted))
    story.append(Spacer(1, 6*mm))
    story.append(Paragraph("Sales Report", title))
    story.append(Paragraph(f"Period: {escape(period)}", muted))
    story.append(Spacer(1, 4*mm))
    story.append(HRFlowable(width="100%", color=colors.HexColor('#e2e8f0'), thickness=1))
    story.append(Spacer(1, 6*mm))

    # Summary grid
    def stat(label_text, value_text):
        return [Paragraph(label_text.upper(), stat_label), Paragraph(value_text, stat_value)]

    summary = Table([
        [
            stat("Total Revenue", f"Rs. {float(revenue):,.2f}"),
            stat("Total Bills", f"{total_bills}"),
        ],
        [
            stat("Products Sold", f"{int(products_sold)}"),
            stat("Average Bill", f"Rs. {average_bill:,.2f}"),
        ],
    ], colWidths=[85*mm, 85*mm])

    summary.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('BOX', (0, 0), (-1, -1), 0.8, colors.HexColor('#e2e8f0')),
        ('INNERGRID', (0, 0), (-1, -1), 0.8, colors.HexColor('#e2e8f0')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(summary)

    # Best customer
    story.append(Paragraph("Best Customer", section))
    if best_customer and best_customer[1] and float(best_customer[1]) > 0:
        story.append(Paragraph(
            f"{escape(best_customer[0])} &nbsp;&nbsp; "
            f"<font color='#059669'><b>Rs. {float(best_customer[1]):,.2f}</b></font> spent",
            styles['Normal']
        ))
    else:
        story.append(Paragraph("No customer purchases in this period.", muted))

    # Top selling products
    story.append(Paragraph("Top Selling Products", section))

    if top_products:
        rows = [["#", "Product", "Quantity Sold"]]
        for i, (name, qty) in enumerate(top_products, 1):
            rows.append([str(i), escape(name), str(int(qty))])

        products_table = Table(rows, colWidths=[15*mm, 115*mm, 40*mm])
        products_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (2, 0), (2, -1), 'RIGHT'),
            ('TOPPADDING', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
            ('LINEBELOW', (0, 1), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
        ]))
        story.append(products_table)
    else:
        story.append(Paragraph("No products sold in this period.", muted))

    story.append(Spacer(1, 14*mm))
    story.append(HRFlowable(width="100%", color=colors.HexColor('#e2e8f0'), thickness=1))
    story.append(Spacer(1, 3*mm))
    story.append(Paragraph(f"Generated on {generated}", muted))

    # Footer with page numbers on every page
    def draw_footer(canvas_obj, doc_obj):
        canvas_obj.saveState()
        canvas_obj.setFont("Helvetica", 8)
        canvas_obj.setFillColor(colors.HexColor('#64748b'))
        canvas_obj.drawCentredString(
            A4[0] / 2, 12*mm,
            f"Retail Shop Management System  |  Page {canvas_obj.getPageNumber()}"
        )
        canvas_obj.restoreState()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=20*mm, rightMargin=20*mm,
        topMargin=18*mm, bottomMargin=20*mm,
        title="Sales Report",
    )
    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f'sales_report_{start_date}_to_{end_date}.pdf',
        mimetype='application/pdf'
    )
@app.route('/add_user', methods=['GET', 'POST'])
def add_user():

    if session.get('role') != 'admin':
        flash("Access Denied", "danger")
        return redirect('/dashboard')

    if request.method == 'POST':

        username = request.form['username'].strip()
        password = request.form['password']
        role = request.form['role']

        if role not in ('cashier', 'manager'):
            flash("Invalid role selected.", "danger")
            return redirect('/add_user')

        if len(username) < 3 or len(password) < 6:
            flash("Username needs 3+ characters and password needs 6+.", "danger")
            return redirect('/add_user')

        conn = get_connection()
        cur = conn.cursor()

        try:
            cur.execute("""
                INSERT INTO admins (username, password, role)
                VALUES (%s, %s, %s)
            """, (username, password, role))
            conn.commit()

            flash("User added successfully.", "success")
            return redirect('/users')

        except Exception:
            conn.rollback()
            flash("That username already exists. Please choose another.", "danger")
            return redirect('/add_user')

        finally:
            cur.close()
            conn.close()

    return render_template('add_user.html')


@app.route('/delete_user/<int:id>')
def delete_user(id):

    if session.get('role') != 'admin':
        flash("Access Denied", "danger")
        return redirect('/dashboard')

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT username, role FROM admins WHERE id=%s", (id,))
    target = cur.fetchone()

    if not target:
        cur.close()
        conn.close()
        flash("User not found.", "danger")
        return redirect('/users')

    target_username, target_role = target

    if target_username == session.get('user'):
        cur.close()
        conn.close()
        flash("You cannot delete the account you are logged in with.", "danger")
        return redirect('/users')

    if target_role == 'admin':
        cur.close()
        conn.close()
        flash("Admin accounts cannot be deleted from this page.", "danger")
        return redirect('/users')

    cur.execute("DELETE FROM admins WHERE id=%s", (id,))
    conn.commit()

    cur.close()
    conn.close()

    flash("User deleted.", "success")
    return redirect('/users')

@app.route('/users')
def users():

    if session.get('role') != 'admin':
        flash("Access Denied", "danger")
        return redirect('/dashboard')

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT id, username, role
        FROM admins
        ORDER BY id
    """)

    users_list = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        'users.html',
        users=users_list
    )
@app.route('/daily_report')
def daily_report():

    if 'user' not in session:
        return redirect('/')

    from datetime import datetime as dt, timezone

    # Today's date in IST (the server runs in UTC)
    ist_now = dt.now(timezone.utc) + timedelta(hours=5, minutes=30)
    today = ist_now.date().isoformat()
    selected_date = request.args.get('date') or today

    # sale_date is stored in UTC, so shift it to IST before comparing dates
    IST_DAY = "DATE(sale_date + INTERVAL '5 hours 30 minutes')"

    conn = get_connection()
    cur = conn.cursor()

    # Totals
    cur.execute(f"""
        SELECT
            COALESCE(SUM(total_amount), 0),
            COUNT(*),
            COALESCE(SUM(quantity), 0)
        FROM sales
        WHERE {IST_DAY} = %s
    """, (selected_date,))
    today_revenue, today_bills, products_sold = cur.fetchone()

    # Top product of the day
    cur.execute(f"""
        SELECT p.product_name, SUM(s.quantity) AS qty
        FROM sales s
        JOIN products p ON s.product_id = p.id
        WHERE DATE(s.sale_date + INTERVAL '5 hours 30 minutes') = %s
        GROUP BY p.product_name
        ORDER BY qty DESC
        LIMIT 1
    """, (selected_date,))
    top_product = cur.fetchone()

    # Best customer of the day
    cur.execute(f"""
        SELECT customer_name, SUM(total_amount) AS spent
        FROM sales
        WHERE {IST_DAY} = %s
          AND customer_name IS NOT NULL
          AND customer_name <> ''
        GROUP BY customer_name
        ORDER BY spent DESC
        LIMIT 1
    """, (selected_date,))
    best_customer = cur.fetchone()

    # Individual sales
    cur.execute("""
        SELECT
            s.id,
            s.customer_name,
            p.product_name,
            s.quantity,
            s.total_amount,
            s.sale_date + INTERVAL '5 hours 30 minutes'
        FROM sales s
        JOIN products p ON s.product_id = p.id
        WHERE DATE(s.sale_date + INTERVAL '5 hours 30 minutes') = %s
        ORDER BY s.id DESC
    """, (selected_date,))
    rows = cur.fetchall()

    cur.close()
    conn.close()

    sales = [
        (
            r[0],
            r[1] or "Walk-in Customer",
            r[2],
            r[3],
            float(r[4]),
            r[5].strftime('%I:%M %p'),
        )
        for r in rows
    ]

    today_revenue = float(today_revenue)
    average_bill = today_revenue / today_bills if today_bills else 0

    return render_template(
        'daily_report.html',
        selected_date=selected_date,
        today=today,
        today_revenue=today_revenue,
        today_bills=today_bills,
        products_sold=int(products_sold),
        average_bill=average_bill,
        top_product=top_product,
        best_customer=best_customer,
        sales=sales,
    )

@app.route('/get_product_by_barcode')
def get_product_by_barcode():

    if 'user' not in session:
        return {"error": "Not logged in"}, 401

    barcode = (request.args.get('barcode') or '').strip()

    if not barcode:
        return {"error": "No barcode given"}, 400

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT id, product_name, price, stock
        FROM products
        WHERE barcode = %s
    """, (barcode,))

    product = cur.fetchone()

    cur.close()
    conn.close()

    if not product:
        return {"error": "Product not found"}, 404

    return {
        "id": product[0],
        "name": product[1],
        "price": float(product[2]),
        "stock": product[3]
    }
@app.route('/customers')
def customers():

    if 'user' not in session:
        return redirect('/')

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT id, customer_name, phone
        FROM customers
        ORDER BY customer_name
    """)

    customers = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        'customers.html',
        customers=customers
    )
@app.route('/customer/<int:id>')
def customer_details(id):

    if 'user' not in session:
        return redirect('/')

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT id, customer_name, phone
        FROM customers
        WHERE id = %s
    """, (id,))
    customer = cur.fetchone()

    if not customer:
        cur.close()
        conn.close()
        flash("Customer not found.", "danger")
        return redirect('/customers')

    # Sales are matched by name, the same way the sales table stores them
    cur.execute("""
        SELECT
            COALESCE(SUM(total_amount), 0),
            COUNT(*),
            MAX(sale_date)
        FROM sales
        WHERE customer_name = %s
    """, (customer[1],))
    stats = cur.fetchone()

    cur.execute("""
        SELECT
            s.id,
            p.product_name,
            s.quantity,
            s.total_amount,
            s.sale_date
        FROM sales s
        JOIN products p ON s.product_id = p.id
        WHERE s.customer_name = %s
        ORDER BY s.sale_date DESC
    """, (customer[1],))
    rows = cur.fetchall()

    cur.close()
    conn.close()

    def to_ist(value):
        if not value:
            return "—"
        return (value + timedelta(hours=5, minutes=30)).strftime('%d-%m-%Y %I:%M %p')

    total_spent = float(stats[0])
    bill_count = stats[1]
    last_purchase = to_ist(stats[2])
    average_bill = total_spent / bill_count if bill_count else 0

    purchases = [
        (r[0], r[1], r[2], float(r[3]), to_ist(r[4]))
        for r in rows
    ]

    return render_template(
        'customer_details.html',
        customer=customer,
        total_spent=total_spent,
        bill_count=bill_count,
        last_purchase=last_purchase,
        average_bill=average_bill,
        purchases=purchases
    )
@app.errorhandler(Exception)
def handle_error(e):
    from werkzeug.exceptions import HTTPException

    # Keep normal pages like 404 working
    if isinstance(e, HTTPException):
        return e

    # Log the real error for you, and show visitors a friendly message
    print("APP ERROR:", e)
    flash("Something went wrong. Please try again.", "danger")
    return redirect('/dashboard' if 'user' in session else '/')

if __name__ == '__main__':
    app.run(debug=False)