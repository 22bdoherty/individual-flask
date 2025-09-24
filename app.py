from flask import Flask, jsonify, request
from flask_cors import CORS
from dotenv import load_dotenv
import os, mysql.connector

load_dotenv()
app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": "*"}})

def get_db():
	return mysql.connector.connect(
		host=os.getenv("DB_HOST","127.0.0.1"),
		port=int(os.getenv("DB_PORT","3306")),
		user=os.getenv("DB_USER","root"),
		password=os.getenv("DB_PASS",""),
		database=os.getenv("DB_NAME","sakila"),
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
		cur.close(); cnx.close()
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
		cur.close(); cnx.close()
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
		cur.close(); cnx.close()
		if not row:
			return {"error":"not found"}, 404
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
		cur.close(); cnx.close()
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
		cur.close(); cnx.close()
		if not row:
			return {"error":"not found"}, 404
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
		cur.close(); cnx.close()
		return jsonify(rows)
	except Exception as e:
		return {"error": str(e)}, 500

@app.get("/api/films/search")
def films_search():
	try:
		by = request.args.get("by","title").lower()
		q = request.args.get("q","").strip()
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
				WHERE CONCAT(a.first_name,' ',a.last_name) LIKE %s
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
		cur.close(); cnx.close()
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
			return {"error":"film_id and customer_id required"}, 400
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
			cur.close(); cnx.close()
			return {"error":"no copies available"}, 400
		inv_id = row["inventory_id"]
		cur = cnx.cursor()
		cur.execute("""
			INSERT INTO rental (rental_date, inventory_id, customer_id, staff_id)
			VALUES (NOW(), %s, %s, %s)
		""", (inv_id, customer_id, staff_id))
		cnx.commit()
		rental_id = cur.lastrowid
		cur.close(); cnx.close()
		return {"rental_id": rental_id, "inventory_id": inv_id}
	except Exception as e:
		return {"error": str(e)}, 500

if __name__ == "__main__":
	app.run(host="127.0.0.1", port=5000, debug=True)
