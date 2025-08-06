# Use an official Python runtime as a parent image
FROM python:3.9-slim

# Set the working directory in the container
WORKDIR /app

# Copy the current directory contents into the container at /app
COPY . /app

# Install any needed dependencies specified in requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Make port 8080 available to the world outside this container
# Cloud Run typically uses port 8080 by default
EXPOSE 8080

# Define environment variable for Flask (if you were running Flask directly)
# ENV FLASK_APP=main.py

# Run the application using Gunicorn (a production-ready WSGI HTTP server)
# Gunicorn will run your Flask app, and the Discord bot will be in a separate thread.
# The --timeout 0 is important for long-running connections like Discord bot's websocket
# The --worker-class gevent is often used for async Flask apps, but for this
# simple threading model, default sync workers are fine.
# If you encounter issues with concurrent requests, consider using an async worker class
# like 'gevent' or 'meinheld' and ensuring all Discord operations are properly awaited.
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 0 main:app