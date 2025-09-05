# oscope_page.py
from flask import Blueprint, render_template

bp = Blueprint('oscope', __name__, template_folder='templates')

@bp.route('/oscope')
def oscilloscope_page():
    return render_template("oscope.html")

# No /video route — handled by Pi via http://10.0.0.2:5001/video
