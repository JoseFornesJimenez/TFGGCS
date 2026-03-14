from http.server import HTTPServer, SimpleHTTPRequestHandler
import os

class MyHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(__file__), **kwargs)

def run_server(port=8000):
    server_address = ('', port)
    httpd = HTTPServer(server_address, MyHandler)
    print(f'🌐 Servidor iniciado en http://localhost:{port}')
    print(f'📍 Accede al mapa en http://localhost:{port}/map_tracker.html')
    print('Presiona Ctrl+C para detener el servidor')
    httpd.serve_forever()

if __name__ == '__main__':
    run_server()
