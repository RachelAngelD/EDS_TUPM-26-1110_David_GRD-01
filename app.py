
import os
from pathlib import Path
from functools import lru_cache

from flask import (
    Flask,
    render_template,
    redirect,
    url_for,
    flash,
    send_from_directory
)

from flask_login import (
    LoginManager,
    login_user,
    logout_user,
    login_required,
    current_user
)

from flask_wtf.csrf import CSRFProtect

from models import db, User
from forms import SignupForm, LoginForm

from analysis.data_pipeline import process_dataset
from analysis.visualizations import generate_all_visualizations


# ==================================================
# 1. CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent

STATIC_OUTPUT = BASE_DIR / "outputs" / "static"
ANIMATION_OUTPUT = BASE_DIR / "outputs" / "animations"

SELECTED_YEAR = 2013

app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY",
    "development-secret-key-change-before-deployment"
)

app.config["SQLALCHEMY_DATABASE_URI"] = (
    "sqlite:///" + str(BASE_DIR / "instance" / "engineering_data.db")
)

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

Path(app.instance_path).mkdir(parents=True, exist_ok=True)

db.init_app(app)

csrf = CSRFProtect(app)


# ==================================================
# 2. LOGIN MANAGER
# ==================================================

login_manager = LoginManager()
login_manager.init_app(app)

login_manager.login_view = "login"

login_manager.login_message = (
    "Please log in to access the research dashboard."
)

login_manager.login_message_category = "info"


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


# ==================================================
# 3. RESEARCH DATA PROCESSING
# ==================================================

@lru_cache(maxsize=1)
def get_research_results():

    app.logger.info("Starting full research analysis...")

    data, results = process_dataset(
        selected_year=SELECTED_YEAR
    )

    app.logger.info("Generating visualizations...")

    generate_all_visualizations(data, results)

    app.logger.info("Research analysis completed.")

    return results


# ==================================================
# 4. HOME
# ==================================================

@app.route("/")
def index():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


# ==================================================
# 5. SIGNUP
# ==================================================

@app.route("/signup", methods=["GET", "POST"])
def signup():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = SignupForm()

    if form.validate_on_submit():

        username = form.username.data.strip()
        email = form.email.data.strip().lower()

        existing_user = User.query.filter(
            (User.username == username) |
            (User.email == email)
        ).first()

        if existing_user:

            flash(
                "That username or email is already registered.",
                "error"
            )

            return render_template("signup.html", form=form)

        user = User(
            username=username,
            email=email
        )

        user.set_password(form.password.data)

        db.session.add(user)
        db.session.commit()

        flash(
            "Account created successfully. You can now log in.",
            "success"
        )

        return redirect(url_for("login"))

    return render_template("signup.html", form=form)


# ==================================================
# 6. LOGIN
# ==================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = LoginForm()

    if form.validate_on_submit():

        username = form.username.data.strip()

        user = User.query.filter_by(
            username=username
        ).first()

        if user and user.check_password(form.password.data):

            login_user(user)

            flash("Welcome back!", "success")

            return redirect(url_for("dashboard"))

        flash(
            "Incorrect username or password.",
            "error"
        )

    return render_template("login.html", form=form)


# ==================================================
# 7. LOGOUT
# ==================================================

@app.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()

    flash("You have been logged out.", "success")

    return redirect(url_for("login"))


# ==================================================
# 8. DASHBOARD
# ==================================================

@app.route("/dashboard")
@login_required
def dashboard():

    try:

        results = get_research_results()

        statistics = results["statistics"]
        daily_statistics = results["daily_statistics"]
        peak_statistics = results["peak_statistics"]

        comparison = results[
            "day_comparison"
        ].to_dict(orient="records")

        correlation = results["correlation"]

        results_households = results[
            "daily_consumption"
        ]["household_id"].nunique()

        return render_template(
            "dashboard.html",
            statistics=statistics,
            daily_statistics=daily_statistics,
            peak_statistics=peak_statistics,
            comparison=comparison,
            correlation=correlation,
            results_households=results_households,
            selected_year=SELECTED_YEAR
        )

    except Exception:

        app.logger.exception("Dashboard analysis failed.")

        flash(
            "Unable to load research data. "
            "Check the terminal for error details.",
            "error"
        )

        return render_template(
            "dashboard.html",
            statistics=None,
            daily_statistics=None,
            peak_statistics=None,
            comparison=[],
            correlation=None,
            results_households=None,
            selected_year=SELECTED_YEAR
        )


# ==================================================
# 9. DATASET PAGE
# ==================================================

@app.route("/dataset")
@login_required
def dataset():

    try:
        results = get_research_results()

        return render_template(
            "dataset.html",
            selected_year=SELECTED_YEAR,
            dataset_info=results["dataset_info"],
            cleaned_preview=results["cleaned_preview"].to_dict(
                orient="records"
            )
        )

    except Exception:
        app.logger.exception("Dataset page failed.")

        flash(
            "Unable to load dataset information. "
            "Check the terminal for error details.",
            "error"
        )

        return render_template(
            "dataset.html",
            selected_year=SELECTED_YEAR,
            dataset_info=None,
            cleaned_preview=[]
        )


# ==================================================
# 10. METHODOLOGY PAGE
# ==================================================

@app.route("/methodology")
@login_required
def methodology():

    return render_template(
        "methodology.html",
        selected_year=SELECTED_YEAR
    )


# ==================================================
# 11. ABOUT PAGE
# ==================================================

@app.route("/about")
@login_required
def about():

    return render_template(
        "about.html",
        selected_year=SELECTED_YEAR
    )


# ==================================================
# 12. STATIC GRAPHS
# ==================================================

@app.route("/research/graph/<filename>")
@login_required
def research_graph(filename):

    allowed_files = {
        "consumption_distribution.png",
        "weekday_weekend_comparison.png",
        "hourly_consumption_profile.png"
    }

    if filename not in allowed_files:
        return "Graph not found.", 404

    return send_from_directory(
        STATIC_OUTPUT,
        filename
    )


# ==================================================
# 13. INTERACTIVE ANIMATIONS
# ==================================================

@app.route("/research/animation/<filename>")
@login_required
def research_animation(filename):

    allowed_files = {
        "monthly_consumption_animation.html",
        "household_consumption_animation.html"
    }

    if filename not in allowed_files:
        return "Animation not found.", 404

    return send_from_directory(
        ANIMATION_OUTPUT,
        filename
    )


# ==================================================
# 14. DATABASE INITIALIZATION
# ==================================================

with app.app_context():
    db.create_all()


# ==================================================
# 15. RUN APPLICATION
# ==================================================

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        use_reloader=False,
        threaded=True
    )
