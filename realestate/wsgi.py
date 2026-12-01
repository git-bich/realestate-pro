from app import app as application

app = application

if __name__ == "__main__":
    import os
    from waitress import serve
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", 5000))
    print(f"Production WSGI server running on http://{host}:{port}")
    serve(application, host=host, port=port)
