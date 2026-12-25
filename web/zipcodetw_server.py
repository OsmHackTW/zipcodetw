#!/usr/bin/env python

import zipcodetw
from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

@app.route('/')
def index():
    return render_template('finder.html')

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/api/find')
def api_find():
    return jsonify(result=zipcodetw.find(request.values.get('address', '')))

if __name__ == '__main__':
    # FLASK_DEBUG=1 turns the debug mode on; don't do it on a public server
    app.run()
