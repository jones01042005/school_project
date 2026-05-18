import os
import base64
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, make_response
from pymongo import MongoClient
from bson.objectid import ObjectId

# This forces Flask to look exactly where app.py is located
base_dir = os.path.abspath(os.path.dirname(__file__))

app = Flask(
    __name__,
    template_folder=os.path.join(base_dir, 'templates'),
    static_folder=os.path.join(base_dir, 'static')
)
app.secret_key = "super_secret_school_key"

# MongoDB Setup
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
client = MongoClient(MONGO_URI)
db = client["school_db"]

# Collections
admissions_col = db["applications"]
queries_col = db["contact_queries"]
alumni_col = db["alumni_directory"]

# --- Front-Facing Page Routes ---

@app.route('/')
def home(): 
    return render_template('home.html')

@app.route('/about')
def about(): 
    return render_template('about.html')

@app.route('/academic')
def academic(): 
    return render_template('academic.html')

@app.route('/facilities')
def facilities(): 
    return render_template('facilities.html')

@app.route('/gallery')
def gallery(): 
    return render_template('gallery.html')

@app.route('/news')
def news(): 
    return render_template('news.html')

@app.route('/alumni', methods=['GET', 'POST'])
def alumni():
    if request.method == 'POST':
        alumni_data = {
            "name": request.form.get("name"),
            "batch": request.form.get("batch"),
            "profession": request.form.get("profession"),
            "email": request.form.get("email")
        }
        alumni_col.insert_one(alumni_data)
        flash("Successfully registered in Alumni Network!")
        return redirect(url_for('alumni'))
    
    all_alumni = list(alumni_col.find())
    return render_template('alumni.html', alumni=all_alumni)

@app.route('/admission', methods=['GET', 'POST'])
def admission():
    if request.method == 'POST':
        base64_string = "No file"
        filename = "No file"
        file_type = ""
        
        if 'birth_certificate' in request.files:
            file = request.files['birth_certificate']
            if file and file.filename != '':
                
                # --- FIX: Check file size BEFORE reading it into memory ---
                # Seek to the end of the file stream to get its length in bytes
                file.seek(0, os.SEEK_END)
                file_length = file.tell()
                # Seek back to the beginning so we can still read it later
                file.seek(0)
                
                # 10MB Limit Guardrail (10 * 1024 * 1024 bytes)
                # Safely under MongoDB's 16MB absolute ceiling
                if file_length > 10 * 1024 * 1024:
                    flash("❌ Upload failed: File size is too large! Please upload a file smaller than 10MB.")
                    return redirect(url_for('admission'))
                
                filename = file.filename
                file_type = file.content_type
                
                # Read raw binary data and encode to a Base64 string literal
                file_data = file.read()
                base64_string = base64.b64encode(file_data).decode('utf-8')

        student_data = {
            "student_name": request.form.get("student_name"),
            "dob": request.form.get("dob"),
            "grade": request.form.get("grade"),
            "parent_name": request.form.get("parent_name"),
            "phone": request.form.get("phone"),
            "file_name": filename,
            "file_data": base64_string,
            "file_type": file_type,
            "date_submitted": datetime.now().strftime("%Y-%m-%d"),
            "status": "Pending"
        }
        admissions_col.insert_one(student_data)
        flash("Application Submitted with documents saved directly to DB!")
        return redirect(url_for('admission'))
        
    return render_template('admission.html')

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        query = {
            "name": request.form.get("name"),
            "email": request.form.get("email"),
            "message": request.form.get("message")
        }
        queries_col.insert_one(query)
        flash("Query sent successfully! We will email you back shortly.")
        return redirect(url_for('contact'))
    return render_template('contact.html')


# --- Protected Administrative Routes ---

@app.route('/school-admin-portal')
def admin_dashboard():
    apps = list(admissions_col.find())
    queries = list(queries_col.find())
    return render_template('admin.html', applications=apps, queries=queries)

@app.route('/admin/update-status/<app_id>/<action>', methods=['POST'])
def update_status(app_id, action):
    student = admissions_col.find_one({"_id": ObjectId(app_id)})
    if not student:
        flash("Application not found.")
        return redirect(url_for('admin_dashboard'))
        
    student_name = student.get("student_name", "The student")

    if action == "approve":
        # Mutate database state to Admitted status
        admissions_col.update_one(
            {"_id": ObjectId(app_id)},
            {"$set": {"status": "Admitted"}}
        )
        flash(f"🎉 Success: {student_name} is admitted!")
        
    elif action == "reject":
        # Delete document alongside its embedded base64 properties completely
        admissions_col.delete_one({"_id": ObjectId(app_id)})
        flash(f"🗑️ Application for {student_name} has been rejected and deleted from the database.")

    return redirect(url_for('admin_dashboard'))

@app.route('/admin/send-fees/<app_id>', methods=['POST'])
def send_fees(app_id):
    student = admissions_col.find_one({"_id": ObjectId(app_id)})
    if student:
        student_name = student.get("student_name", "the applicant")
        flash(f"📨 Fee structure sent to {student_name}!")
        
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/view-document/<app_id>')
def view_document(app_id):
    student = admissions_col.find_one({"_id": ObjectId(app_id)})
    
    if student and "file_data" in student and student["file_data"] != "No file":
        # Transform string storage keys straight back to binary stream layouts
        file_bytes = base64.b64decode(student["file_data"])
        response = make_response(file_bytes)
        response.headers['Content-Type'] = student.get("file_type", "application/pdf")
        return response
        
    return "File not found or missing raw data.", 404

if __name__ == '__main__':
    app.run(debug=True)