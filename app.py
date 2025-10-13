from flask import Flask, jsonify, request
from flask_cors import CORS
from dotenv import load_dotenv
from datetime import datetime
import os, mysql.connector

load_dotenv()
app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": "*"}})

def get_db():
	return mysql.connector.connect(
		host=os.getenv("DB_HOST", "127.0.0.1"),
		port=int(os.getenv("DB_PORT", "3306")),
		user=os.getenv("DB_USER", "root"),
		password=os.getenv("DB_PASS", ""),
		database=os.getenv("DB_NAME", "sakila"),
	)

@app.get("/")
def home():
	return "<p>Hello, World!</p>"

@app.get("/api/health")
def health():
	return {"ok": True}

@app.get("/api/ping-db")
def ping_db():
	try:
		cnx = get_db()
		cur = cnx.cursor()
		cur.execute("SELECT 1")
		_ = cur.fetchone()
		cur.close()
		cnx.close()
		return {"db": "ok"}
	except Exception as e:
		return {"db": "error", "message": str(e)}, 500

@app.get("/api/top-films")
def top_films():
	try:
		cnx = get_db()
		cur = cnx.cursor(dictionary=True)
		cur.execute("""
			SELECT f.film_id, f.title, COUNT(r.rental_id) AS rental_count
			FROM film AS f
			JOIN inventory AS i ON i.film_id = f.film_id
			JOIN rental   AS r ON r.inventory_id = i.inventory_id
			GROUP BY f.film_id, f.title
			ORDER BY rental_count DESC, f.film_id
			LIMIT 5
		""")
		rows = cur.fetchall()
		cur.close()
		cnx.close()
		return jsonify(rows)
	except Exception as e:
		return {"error": str(e)}, 500

@app.get("/api/films/<int:film_id>")
def film_detail(film_id):
	try:
		cnx = get_db()
		cur = cnx.cursor(dictionary=True)
		cur.execute("""
			SELECT f.film_id, f.title, f.description, f.release_year,
			       l.name AS language, f.length, f.rating,
			       f.rental_duration, f.rental_rate, f.replacement_cost,
			       IFNULL(c.name, '') AS category
			FROM film f
			JOIN language l ON l.language_id = f.language_id
			LEFT JOIN film_category fc ON fc.film_id = f.film_id
			LEFT JOIN category c ON c.category_id = fc.category_id
			WHERE f.film_id = %s
			LIMIT 1
		""", (film_id,))
		row = cur.fetchone()
		cur.close()
		cnx.close()
		if not row:
			return {"error": "not found"}, 404
		return jsonify(row)
	except Exception as e:
		return {"error": str(e)}, 500

@app.get("/api/top-actors")
def top_actors():
	try:
		cnx = get_db()
		cur = cnx.cursor(dictionary=True)
		cur.execute("""
			SELECT a.actor_id, a.first_name, a.last_name, COUNT(DISTINCT i.film_id) AS movies
			FROM actor a
			JOIN film_actor fa ON fa.actor_id = a.actor_id
			JOIN inventory i ON i.film_id = fa.film_id
			GROUP BY a.actor_id, a.first_name, a.last_name
			ORDER BY movies DESC, a.actor_id
			LIMIT 5
		""")
		rows = cur.fetchall()
		cur.close()
		cnx.close()
		return jsonify(rows)
	except Exception as e:
		return {"error": str(e)}, 500

@app.get("/api/actors/<int:actor_id>")
def actor_detail(actor_id):
	try:
		cnx = get_db()
		cur = cnx.cursor(dictionary=True)
		cur.execute("""
			SELECT a.actor_id, a.first_name, a.last_name, COUNT(DISTINCT i.film_id) AS movies
			FROM actor a
			LEFT JOIN film_actor fa ON fa.actor_id = a.actor_id
			LEFT JOIN inventory i ON i.film_id = fa.film_id
			WHERE a.actor_id = %s
			GROUP BY a.actor_id, a.first_name, a.last_name
			LIMIT 1
		""", (actor_id,))
		row = cur.fetchone()
		cur.close()
		cnx.close()
		if not row:
			return {"error": "not found"}, 404
		return jsonify(row)
	except Exception as e:
		return {"error": str(e)}, 500

@app.get("/api/actors/<int:actor_id>/top-films")
def actor_top_films(actor_id):
	try:
		cnx = get_db()
		cur = cnx.cursor(dictionary=True)
		cur.execute("""
			SELECT f.film_id, f.title, COUNT(r.rental_id) AS rental_count
			FROM film f
			JOIN film_actor fa ON fa.film_id = f.film_id
			JOIN inventory i ON i.film_id = f.film_id
			JOIN rental r ON r.inventory_id = i.inventory_id
			WHERE fa.actor_id = %s
			GROUP BY f.film_id, f.title
			ORDER BY rental_count DESC, f.film_id
			LIMIT 5
		""", (actor_id,))
		rows = cur.fetchall()
		cur.close()
		cnx.close()
		return jsonify(rows)
	except Exception as e:
		return {"error": str(e)}, 500

@app.get("/api/films/search")
def films_search():
	try:
		by = request.args.get("by", "title").lower()
		q = request.args.get("q", "").strip()
		if not q:
			return jsonify([])
		cnx = get_db()
		cur = cnx.cursor(dictionary=True)
		if by == "actor":
			cur.execute("""
				SELECT DISTINCT f.film_id, f.title
				FROM film f
				JOIN film_actor fa ON fa.film_id = f.film_id
				JOIN actor a ON a.actor_id = fa.actor_id
				WHERE CONCAT(a.first_name, ' ', a.last_name) LIKE %s
				ORDER BY f.title
				LIMIT 50
			""", (f"%{q}%",))
		elif by == "category":
			cur.execute("""
				SELECT DISTINCT f.film_id, f.title
				FROM film f
				JOIN film_category fc ON fc.film_id = f.film_id
				JOIN category c ON c.category_id = fc.category_id
				WHERE c.name LIKE %s
				ORDER BY f.title
				LIMIT 50
			""", (f"%{q}%",))
		else:
			cur.execute("""
				SELECT f.film_id, f.title
				FROM film f
				WHERE f.title LIKE %s
				ORDER BY f.title
				LIMIT 50
			""", (f"%{q}%",))
		rows = cur.fetchall()
		cur.close()
		cnx.close()
		return jsonify(rows)
	except Exception as e:
		return {"error": str(e)}, 500

@app.post("/api/rent")
def rent_film():
	try:
		data = request.get_json(silent=True) or {}
		film_id = int(data.get("film_id", 0))
		customer_id = int(data.get("customer_id", 0))
		store_id = int(data.get("store_id", 1))
		staff_id = int(data.get("staff_id", 1))
		if not film_id or not customer_id:
			return {"error": "film_id and customer_id required"}, 400
		cnx = get_db()
		cur = cnx.cursor(dictionary=True)
		cur.execute("""
			SELECT i.inventory_id
			FROM inventory i
			WHERE i.film_id = %s AND i.store_id = %s
			  AND NOT EXISTS (
				SELECT 1 FROM rental r
				WHERE r.inventory_id = i.inventory_id AND r.return_date IS NULL
			  )
			LIMIT 1
		""", (film_id, store_id))
		row = cur.fetchone()
		if not row:
			cur.close()
			cnx.close()
			return {"error": "no copies available"}, 400
		inv_id = row["inventory_id"]
		cur = cnx.cursor()
		cur.execute("""
			INSERT INTO rental (rental_date, inventory_id, customer_id, staff_id)
			VALUES (NOW(), %s, %s, %s)
		""", (inv_id, customer_id, staff_id))
		cnx.commit()
		rental_id = cur.lastrowid
		cur.close()
		cnx.close()
		return {"rental_id": rental_id, "inventory_id": inv_id}
	except Exception as e:
		return {"error": str(e)}, 500

@app.get("/api/customers")
def customers_list():
	try:
		q = (request.args.get("search") or "").strip()
		page = max(1, int(request.args.get("page", 1)))
		size = max(1, min(50, int(request.args.get("size", 20))))
		offset = (page - 1) * size
		cnx = get_db()
		cur = cnx.cursor(dictionary=True)
		maybe_id = None
		try:
			maybe_id = int(q)
		except:
			maybe_id = None
		where = "1=1"
		args = []
		if q:
			if maybe_id is not None:
				where = "(c.customer_id = %s OR c.first_name LIKE %s OR c.last_name LIKE %s)"
				args = [maybe_id, f"%{q}%", f"%{q}%"]
			else:
				where = "(c.first_name LIKE %s OR c.last_name LIKE %s)"
				args = [f"%{q}%", f"%{q}%"]
		cur.execute(f"SELECT COUNT(*) AS total FROM customer c WHERE {where}", args)
		total = cur.fetchone()["total"]
		cur.execute(
			f"""
			SELECT c.customer_id, c.first_name, c.last_name, c.email, c.active
			FROM customer c
			WHERE {where}
			ORDER BY c.customer_id
			LIMIT %s OFFSET %s
			""",
			args + [size, offset]
		)
		items = cur.fetchall()
		cur.close()
		cnx.close()
		return jsonify({"items": items, "page": page, "size": size, "total": total})
	except Exception as e:
		return {"error": str(e)}, 500

@app.get("/api/customers/<int:customer_id>")
def customer_detail(customer_id):
	try:
		cnx = get_db()
		cur = cnx.cursor(dictionary=True)
		cur.execute("""
			SELECT c.customer_id, c.first_name, c.last_name, c.email, c.active, c.store_id,
			       a.address, a.address2, a.postal_code, a.phone,
			       ci.city, co.country
			FROM customer c
			JOIN address a ON a.address_id = c.address_id
			JOIN city ci ON ci.city_id = a.city_id
			JOIN country co ON co.country_id = ci.country_id
			WHERE c.customer_id = %s
			LIMIT 1
		""", (customer_id,))
		profile = cur.fetchone()
		if not profile:
			cur.close()
			cnx.close()
			return {"error": "not found"}, 404
		cur.execute("""
			SELECT r.rental_id, r.rental_date, f.film_id, f.title
			FROM rental r
			JOIN inventory i ON i.inventory_id = r.inventory_id
			JOIN film f ON f.film_id = i.film_id
			WHERE r.customer_id = %s AND r.return_date IS NULL
			ORDER BY r.rental_date DESC
		""", (customer_id,))
		current = cur.fetchall()
		cur.execute("""
			SELECT r.rental_id, r.rental_date, r.return_date, f.film_id, f.title
			FROM rental r
			JOIN inventory i ON i.inventory_id = r.inventory_id
			JOIN film f ON f.film_id = i.film_id
			WHERE r.customer_id = %s AND r.return_date IS NOT NULL
			ORDER BY r.rental_date DESC
		""", (customer_id,))
		past = cur.fetchall()
		cur.close()
		cnx.close()
		return jsonify({"profile": profile, "current": current, "past": past})
	except Exception as e:
		return {"error": str(e)}, 500

@app.post("/api/rentals/<int:rental_id>/return")
def return_rental(rental_id):
	try:
		cnx = get_db()
		cur = cnx.cursor()
		cur.execute("""
			UPDATE rental
			SET return_date = NOW()
			WHERE rental_id = %s AND return_date IS NULL
		""", (rental_id,))
		changed = cur.rowcount
		cnx.commit()
		cur.close()
		cnx.close()
		if changed == 0:
			return {"error": "not returnable"}, 400
		return {"ok": True, "rental_id": rental_id}
	except Exception as e:
		return {"error": str(e)}, 500

@app.post("/api/customers")
def create_customer():
	data = request.get_json(silent=True) or {}
	first_name = (data.get("first_name") or "").strip().upper()
	last_name = (data.get("last_name") or "").strip().upper()
	email = (data.get("email") or "").strip()
	store_id = int(data.get("store_id") or 1)
	if not first_name or not last_name:
		return {"ok": False, "error": "first_name and last_name are required"}, 400
	address_id = 1
	now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
	cnx = get_db()
	cur = cnx.cursor(dictionary=True)
	cur.execute("""
		INSERT INTO customer (store_id, first_name, last_name, email, address_id, active, create_date, last_update)
		VALUES (%s, %s, %s, %s, %s, 1, %s, %s)
	""", (store_id, first_name, last_name, email, address_id, now, now))
	cnx.commit()
	new_id = cur.lastrowid
	cur.close()
	cnx.close()
	return {"ok": True, "customer_id": new_id}

@app.put("/api/customers/<int:customer_id>")
def update_customer(customer_id):
	data = request.get_json(silent=True) or {}
	first_name = (data.get("first_name") or "").strip()
	last_name = (data.get("last_name") or "").strip()
	email = (data.get("email") or "").strip()
	active = data.get("active")
	sets = []
	args = []
	if first_name:
		sets.append("first_name = %s")
		args.append(first_name.upper())
	if last_name:
		sets.append("last_name = %s")
		args.append(last_name.upper())
	if email:
		sets.append("email = %s")
		args.append(email)
	if active is not None:
		sets.append("active = %s")
		args.append(1 if str(active) in ("1","true","True") else 0)
	if not sets:
		return {"ok": False, "error": "no fields to update"}, 400
	args.append(customer_id)
	cnx = get_db()
	cur = cnx.cursor()
	cur.execute(f"UPDATE customer SET {', '.join(sets)}, last_update = NOW() WHERE customer_id = %s", args)
	cnx.commit()
	changed = cur.rowcount
	cur.close()
	cnx.close()
	if changed == 0:
		return {"ok": False, "error": "not found"}, 404
	return {"ok": True, "customer_id": customer_id}

@app.delete("/api/customers/<int:customer_id>")
def delete_customer(customer_id):
	try:
		cnx = get_db()
		cur = cnx.cursor()

		# remove payments for this customer
		cur.execute("DELETE FROM payment WHERE customer_id = %s", (customer_id,))
		# remove rentals for this customer
		cur.execute("DELETE FROM rental WHERE customer_id = %s", (customer_id,))
		# remove the customer record
		cur.execute("DELETE FROM customer WHERE customer_id = %s", (customer_id,))
		deleted_customers = cur.rowcount

		cnx.commit()
		cur.close(); cnx.close()

		if deleted_customers == 0:
			return {"ok": False, "error": "not found"}, 404
		return {"ok": True, "customer_id": customer_id, "hard_deleted": True}
	except Exception as e:
		return {"ok": False, "error": str(e)}, 500

if __name__ == "__main__":
	app.run(host="127.0.0.1", port=5000, debug=True)
