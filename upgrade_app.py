from pathlib import Path

path = Path("app.py")
code = path.read_text(encoding="utf-8")

old = '''@app.route("/dataset")
@login_required
def dataset():

    return render_template(
        "dataset.html",
        selected_year=SELECTED_YEAR
    )
'''

new = '''@app.route("/dataset")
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
'''

if old not in code:
    raise SystemExit("Dataset route not found. No changes made.")

path.write_text(code.replace(old, new), encoding="utf-8")
print("SUCCESS: app.py updated.")
