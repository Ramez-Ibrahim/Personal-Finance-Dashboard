# Personal Finance Dashboard

[Watch the video demo](https://youtu.be/pCzgvYa7HQI)

I built this dashboard for my CS50W capstone to answer two questions at a glance. Where did my money go this month? How much is left in each budget?

## A month in the dashboard

1. **Record income and expenses.** Add a transaction, choose a category, and enter the date and amount. Edit or delete entries as needed.
2. **Set spending limits.** Give each expense category a monthly budget. Progress bars show how much you’ve spent and turn red when you go over budget.
3. **Compare spending over time.** A pie chart breaks down expenses by category. A bar chart compares income and expenses month by month.

## How it works

Django handles authentication and keeps each account’s transactions, categories, and budgets separate. The dashboard calculates totals in the database, grouping entries by month and category. JavaScript fetches those results as JSON and renders the charts with Chart.js. Bootstrap 5 adapts the layout to desktop and mobile screens.

## Run locally

Use Python 3.11 or 3.12. In a macOS or Linux terminal, run the following commands.

```bash
git clone https://github.com/Ramez-Ibrahim/Personal-Finance-Dashboard.git
cd Personal-Finance-Dashboard
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python manage.py migrate
python manage.py runserver
```

Open [the dashboard](http://127.0.0.1:8000/) and register a new account. The database starts empty. Set `DJANGO_SECRET_KEY` in each new shell. A new key invalidates existing sessions. Keep the key private.

The settings are for local development with debug mode enabled. The charts and layout use CDN assets and require internet access.

## About

Created by [Ramez Ibrahim](https://github.com/Ramez-Ibrahim) for Harvard’s CS50 Web Programming with Python and JavaScript. Please follow your course’s academic honesty policy and do your own work.
