
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    session,
    flash
)
from db import get_connection
from datetime import timedelta
from datetime import date

from flask import Flask, render_template
from flask import send_file
from reportlab.pdfgen import canvas
import io

app = Flask(__name__)
app.secret_key = "retailshop123"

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

    if request.method == 'POST':

        product_name = request.form['product_name']
        category = request.form['category']
        price = request.form['price']
        stock = request.form['stock']

        conn = get_connection()
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO products
            (product_name, category, price, stock)
            VALUES (%s, %s, %s, %s)
        """,
        (product_name, category, price, stock))

        conn.commit()

        cur.close()
        conn.close()

        return redirect('/products')

    return render_template('add_product.html')
@app.route('/delete_product/<int:id>')
def delete_product(id):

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

@app.route('/invoice/<int:sale_id>')
def invoice(sale_id):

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

        WHERE s.id = %s
    """,
    (sale_id,))

    sale = cur.fetchone()

    cur.close()
    conn.close()

    if not sale:
        return "Invoice not found"

    buffer = io.BytesIO()

    pdf = canvas.Canvas(buffer)

    pdf.setTitle("Invoice")

    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(180, 800, "Retail Shop Invoice")

    pdf.setFont("Helvetica", 12)

    pdf.drawString(100, 740, f"Invoice ID : {sale[0]}")
    pdf.drawString(100, 710, f"Customer : {sale[1]}")
    pdf.drawString(100, 680, f"Product : {sale[2]}")
    pdf.drawString(100, 650, f"Quantity : {sale[3]}")
    pdf.drawString(100, 620, f"Amount : Rs.{sale[4]}")

    pdf.drawString(
        100,
        590,
        f"Date : {sale[5].strftime('%d-%m-%Y %I:%M %p')}"
    )

    pdf.line(100, 560, 500, 560)

    pdf.drawString(
        100,
        530,
        "Thank You For Your Purchase!"
    )

    pdf.save()

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f'invoice_{sale_id}.pdf',
        mimetype='application/pdf'
    )


if __name__ == '__main__':
    app.run(debug=True)