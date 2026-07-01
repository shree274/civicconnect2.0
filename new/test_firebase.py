from firebase_config import db

db.collection("test").document("connection").set({
    "status": "Connected Successfully"
})

print("✅ Firebase Connected Successfully!")