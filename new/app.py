from flask import Flask, render_template, request, redirect, session, jsonify
from flask_session import Session
from firebase_config import db
from firebase_admin import auth
from datetime import datetime

app = Flask(__name__)
app.secret_key = "civicconnect_secret_key"
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"

Session(app)

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/login")
def login():
    return render_template("login.html")


@app.route("/profile")
def profile():
    return render_template("profile.html")

@app.route("/google_login", methods=["POST"])
def google_login():

    data = request.get_json()

    session["user"] = {
        "uid": data["uid"],
        "name": data["name"],
        "email": data["email"],
        "photo": data["photo"]
    }

    return jsonify({"success": True})

@app.route("/verify_token", methods=["POST"])
def verify_token():

    token = request.json["token"]

    # Verify Firebase Token
    decoded_token = auth.verify_id_token(token)

    uid = decoded_token["uid"]
    email = decoded_token.get("email")
    name = decoded_token.get("name")
    photo = decoded_token.get("picture")

    # Save login session
    session["user"] = {
        "uid": uid,
        "name": name,
        "email": email,
        "photo": photo
    }

    user_ref = db.collection("users").document(uid)
    user_doc = user_ref.get()

    # --------------------------
    # CREATE USER IF FIRST LOGIN
    # --------------------------
    if not user_doc.exists:

        user_ref.set({
            "uid": uid,
            "name": name,
            "email": email,
            "photo": photo,
            "phone": "",
            "district": "",
            "city": "",
            "pincode": "",
            "address": "",
            "department": "",
            "role": "Citizen",
            "points": 0,
            "verified": True,
            "created_at": datetime.now().isoformat()
        })

        user_doc = user_ref.get()

    # --------------------------
    # GET USER DATA
    # --------------------------
    user_data = user_doc.to_dict()

    # --------------------------
    # CHECK IF ADMIN CREATED THIS WORKER
    # --------------------------
    workers = db.collection("worker_requests") \
        .where("email", "==", email) \
        .stream()

    for worker in workers:

        worker_data = worker.to_dict()

        if worker_data["status"] == "Pending":

            user_ref.update({

                "role": "Worker",
                "department": worker_data["department"]

            })

            db.collection("worker_requests") \
                .document(worker.id) \
                .update({

                    "status": "Active"

                })

            user_data["role"] = "Worker"
            user_data["department"] = worker_data["department"]

            break

    # --------------------------
    # REFRESH USER DATA
    # --------------------------
    user_data = user_ref.get().to_dict()

    # --------------------------
    # RETURN ROLE
    # --------------------------
    return jsonify({

        "success": True,

        "newUser": False,

        "role": user_data.get("role", "Citizen")

    })

@app.route("/citizen")
def citizen():
    return render_template("citizen.html")


@app.route("/socialdashboard")
def socialdashboard():

    if "user" not in session:
        return redirect("/login")

    uid = session["user"]["uid"]

    user = db.collection("users").document(uid).get().to_dict()

    if user["role"] != "SocialWorker":
        return "Access Denied"

    # Pending complaints
    pending_docs = db.collection("complaints") \
        .where("status", "==", "Pending") \
        .stream()

    pending = []

    for doc in pending_docs:
        c = doc.to_dict()
        c["id"] = doc.id
        pending.append(c)

    # My accepted complaints
    accepted_docs = db.collection("complaints") \
        .where("accepted_by_uid", "==", uid) \
        .where("status", "==", "Accepted") \
        .stream()

    accepted = []

    for doc in accepted_docs:
        c = doc.to_dict()
        c["id"] = doc.id
        accepted.append(c)

    return render_template(
        "socialdashboard.html",
        pending=pending,
        accepted=accepted
    )

@app.route("/worker")
def worker():
    return render_template("worker.html")


@app.route("/leaderboard")
def leaderboard():
    return render_template("leaderboard.html")


@app.route("/community")
def community():
    return render_template("community.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/newcomplaint")
def newcomplaint():
    return render_template("newcomplaint.html")

@app.route("/track")
def track():
    return render_template("track.html")

@app.route("/mycomplaints")
def mycomplaints():

    uid = session["user"]["uid"]

    docs = db.collection("complaints")\
         .where("citizen_uid", "==", uid)\
         .stream()

    complaints = []

    for doc in docs:
        complaint = doc.to_dict()
        complaint["id"] = doc.id
        complaints.append(complaint)

    return render_template(
        "mycomplaints.html",
        complaints=complaints
    )


@app.route("/profile_setup")
def profile_setup():
    return render_template("profile_setup.html")

@app.route("/saveprofile", methods=["POST"])
def saveprofile():

    name = request.form["name"]
    email = request.form["email"]
    phone = request.form["phone"]
    district = request.form["district"]
    city = request.form["city"]
    pincode = request.form["pincode"]
    address = request.form["address"]

    uid = session["user"]["uid"]

    db.collection("users").document(uid).update({
        "name": name,
        "email": email,
        "phone": phone,
        "district": district,
        "city": city,
        "pincode": pincode,
        "address": address
    })

    return redirect("/dashboard")

@app.route("/accept/<complaint_id>")
def accept_complaint(complaint_id):

    if "user" not in session:
        return redirect("/login")

    uid = session["user"]["uid"]

    user = db.collection("users").document(uid).get().to_dict()

    complaint_ref = db.collection("complaints").document(complaint_id)

    complaint = complaint_ref.get().to_dict()

    if complaint["status"] != "Pending":
        return "Already Accepted"

    complaint_ref.update({

        "status": "Accepted",

        "accepted_by": user["name"],

        "accepted_by_uid": uid,

        "accepted_by_role": user["role"]

    })

    if user["role"] == "SocialWorker":
        return redirect("/socialdashboard")

    if user["role"] == "Worker":
        return redirect("/workerdashboard")

    return redirect("/")


@app.route("/submitcomplaint", methods=["POST"])
def submitcomplaint():

    if "user" not in session:
        return redirect("/login")

    title = request.form["title"]
    description = request.form["description"]
    category = request.form["category"]
    priority = request.form["priority"]
    location = request.form["location"]
    landmark = request.form["landmark"]

    user = session["user"]

    db.collection("complaints").add({

        "title": title,
        "description": description,
        "category": category,
        "priority": priority,
        "location": location,
        "landmark": landmark,

        "citizen_uid": user["uid"],
        "citizen_name": user["name"],
        "citizen_email": user["email"],

        "status": "Pending",

        "accepted_by": "",
        "accepted_by_uid": "",
        "accepted_by_role": "",

        "resolved_by": "",
        "resolved_by_uid": "",

        "before_photo": "",
        "after_photo": "",

        "remarks": "",

        "created_at": datetime.now().isoformat()

    })

    return redirect("/dashboard")


@app.route("/logout")
def logout():

    session.clear()

    return redirect("/")

@app.route("/testlogin")
def testlogin():

    session["user"] = {
        "name": "Jeyashree",
        "email": "jeyashree@gmail.com"
    }

    return redirect("/dashboard")
@app.route("/dashboard")
def dashboard():

    if "user" not in session:
        return redirect("/login")

    uid = session["user"]["uid"]

    user = db.collection("users").document(uid).get()

    if not user.exists:
        return redirect("/logout")

    user_data = user.to_dict()

    if user_data["role"] != "Citizen":
        return "Access Denied"

    return render_template(
        "dashboard.html",
        user=session["user"]
    )


@app.route("/viewcomplaint/<complaint_id>")
def viewcomplaint(complaint_id):

    if "user" not in session:
        return redirect("/login")

    doc = db.collection("complaints").document(complaint_id).get()

    complaint = doc.to_dict()

    complaint["id"] = doc.id

    return render_template(
        "viewcomplaint.html",
        complaint=complaint
    )

@app.route("/volunteer")
def volunteer():

    if "user" not in session:
        return redirect("/login")

    return render_template(
        "volunteer.html",
        user=session["user"]
    )


@app.route("/apply_volunteer", methods=["POST"])
def apply_volunteer():

    # User must be logged in
    if "user" not in session:
        return redirect("/login")

    user = session["user"]

    # Check if the user has already applied
    request_ref = db.collection("volunteer_requests").document(user["uid"])

    if request_ref.get().exists:
        return """
        <script>
            alert("You have already submitted a volunteer application.");
            window.location='/dashboard';
        </script>
        """

    # Get form data
    phone = request.form["phone"]
    district = request.form["district"]
    city = request.form["city"]
    occupation = request.form["occupation"]
    experience = request.form["experience"]
    reason = request.form["reason"]

    # Save volunteer request
    request_ref.set({

        "uid": user["uid"],
        "name": user["name"],
        "email": user["email"],
        "phone": phone,
        "district": district,
        "city": city,
        "occupation": occupation,
        "experience": experience,
        "reason": reason,

        "status": "Pending",

        "applied_at": datetime.now().isoformat()

    })

    # Update user document
    db.collection("users").document(user["uid"]).update({

        "volunteer_status": "Pending"

    })

    return """
    <script>
        alert("Volunteer application submitted successfully! Please wait for admin approval.");
        window.location='/dashboard';
    </script>
    """

@app.route("/admin")
def admin():

    if "user" not in session:
        return redirect("/login")

    uid = session["user"]["uid"]

    admin_user = db.collection("users").document(uid).get().to_dict()

    if admin_user["role"] != "Admin":
        return "Access Denied"

    # Volunteer Requests
    volunteer_requests = []

    docs = db.collection("volunteer_requests").stream()

    for doc in docs:
        data = doc.to_dict()
        data["id"] = doc.id
        volunteer_requests.append(data)

    # Social Workers
    social_workers = []

    docs = db.collection("users") \
             .where("role", "==", "SocialWorker") \
             .stream()

    for doc in docs:
        data = doc.to_dict()
        data["id"] = doc.id
        social_workers.append(data)

    # Professional Workers
    workers = []

    docs = db.collection("users") \
             .where("role", "==", "Worker") \
             .stream()

    for doc in docs:
        data = doc.to_dict()
        data["id"] = doc.id
        workers.append(data)

    # Citizens
    citizens = []

    docs = db.collection("users") \
             .where("role", "==", "Citizen") \
             .stream()

    for doc in docs:
        data = doc.to_dict()
        data["id"] = doc.id
        citizens.append(data)

    # Complaints
    complaints = []

    docs = db.collection("complaints").stream()

    for doc in docs:
        data = doc.to_dict()
        data["id"] = doc.id
        complaints.append(data)

    return render_template(
        "admin.html",
        volunteer_requests=volunteer_requests,
        social_workers=social_workers,
        workers=workers,
        citizens=citizens,
        complaints=complaints
    )

@app.route("/approve_volunteer/<uid>")
def approve_volunteer(uid):

    db.collection("volunteer_requests").document(uid).update({
        "status": "Approved"
    })

    db.collection("users").document(uid).update({
        "role": "SocialWorker",
        "volunteer_status": "Approved"
    })

    return redirect("/admin")


@app.route("/reject_volunteer/<request_id>")
def reject_volunteer(request_id):

    if "user" not in session:
        return redirect("/login")

    db.collection("volunteer_requests").document(request_id).update({

        "status": "Rejected"

    })

    return redirect("/admin")




@app.route("/workerdashboard")
def workerdashboard():

    if "user" not in session:
        return redirect("/login")

    uid = session["user"]["uid"]

    pending_docs = db.collection("complaints") \
        .where("status", "==", "Pending") \
        .stream()

    pending = []

    for doc in pending_docs:
        complaint = doc.to_dict()
        complaint["id"] = doc.id
        pending.append(complaint)

    accepted_docs = db.collection("complaints") \
        .where("accepted_by_uid", "==", uid) \
        .where("status", "==", "Accepted") \
        .stream()

    accepted = []

    for doc in accepted_docs:
        complaint = doc.to_dict()
        complaint["id"] = doc.id
        accepted.append(complaint)

    return render_template(
        "workerdashboard.html",
        pending=pending,
        accepted=accepted
    )

@app.route("/add_worker")
def add_worker():

    if "user" not in session:
        return redirect("/login")

    uid = session["user"]["uid"]

    user = db.collection("users").document(uid).get()

    if not user.exists:
        return redirect("/logout")

    if user.to_dict()["role"] != "Admin":
        return "Access Denied"

    return render_template("add_worker.html")

@app.route("/save_worker", methods=["POST"])
def save_worker():

    if "user" not in session:
        return redirect("/login")

    uid = session["user"]["uid"]

    admin = db.collection("users").document(uid).get()

    if admin.to_dict()["role"] != "Admin":
        return "Access Denied"

    name = request.form["name"]
    email = request.form["email"]
    phone = request.form["phone"]
    department = request.form["department"]

    db.collection("worker_requests").add({

        "name": name,
        "email": email,
        "phone": phone,
        "department": department,
        "role": "Worker",
        "status": "Pending"

    })

    return redirect("/admin")

@app.route("/remove_social_worker/<uid>")
def remove_social_worker(uid):

    if "user" not in session:
        return redirect("/login")

    db.collection("users").document(uid).update({

        "role": "Citizen"

    })

    return redirect("/admin")


@app.route("/remove_worker/<uid>")
def remove_worker(uid):

    if "user" not in session:
        return redirect("/login")

    db.collection("users").document(uid).update({

        "role": "Citizen",
        "department": ""

    })

    return redirect("/admin")


    users = db.collection("users") \
        .where("email", "==", volunteer["email"]) \
        .stream()

    for user in users:

        db.collection("users").document(user.id).update({

            "role": "SocialWorker"

        })

    return redirect("/admin")




if __name__ == "__main__":
    app.run(debug=True)k 