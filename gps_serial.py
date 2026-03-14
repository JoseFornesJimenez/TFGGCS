#!/usr/bin/env python3
"""
Script para enviar coordenadas GPS por puerto serial ttyUSB0
"""

import serial
import time
import os
import re

class SerialGPS:
    def __init__(self, port='/dev/ttyUSB0', baudrate=9600):
        """
        Inicializar conexión serial
        
        Args:
            port: Puerto serial (default: /dev/ttyUSB0)
            baudrate: Velocidad de transmisión (default: 9600)
        """
        try:
            self.ser = serial.Serial(
                port=port,
                baudrate=baudrate,
                timeout=1,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE
            )
            print(f"Conectado a {port} a {baudrate} baudios")
            time.sleep(2)  # Esperar estabilización
        except serial.SerialException as e:
            print(f"Error al conectar con {port}: {e}")
            self.ser = None
    
    def send_coordinates(self, lat, lon):
        """
        Enviar coordenadas en formato lat,lon
        
        Args:
            lat: Latitud
            lon: Longitud
        """
        if not self.ser or not self.ser.is_open:
            print("Puerto serial no disponible")
            return False
        
        try:
            # Formato: lat,lon\n
            message = f"{lat},{lon}\n"
            self.ser.write(message.encode('utf-8'))
            print(f"Enviado: {message.strip()}")
            return True
        except Exception as e:
            print(f"Error al enviar: {e}")
            return False
    
    def read_response(self, timeout=2):
        """
        Leer respuesta del puerto serial
        
        Args:
            timeout: Tiempo máximo de espera en segundos
        """
        if not self.ser or not self.ser.is_open:
            print("Puerto serial no disponible")
            return None
        
        try:
            start_time = time.time()
            response = ""
            
            while (time.time() - start_time) < timeout:
                if self.ser.in_waiting > 0:
                    data = self.ser.readline().decode('utf-8', errors='ignore').strip()
                    if data:
                        response = data
                        print(f"Recibido: {response}")
                        break
            
            return response if response else None
        except Exception as e:
            print(f"Error al leer: {e}")
            return None
    
    def parse_txt_file(self, filepath):
        """
        Parsear archivo TXT exportado y extraer coordenadas
        
        Args:
            filepath: Ruta al archivo TXT
            
        Returns:
            Lista de tuplas (lat, lon)
        """
        coordinates = []
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Buscar patrones de coordenadas
            # Formato: "Coordenadas: lat, lon"
            pattern = r'Coordenadas:\s*(-?\d+\.\d+),\s*(-?\d+\.\d+)'
            matches = re.findall(pattern, content)
            
            for lat, lon in matches:
                coordinates.append((float(lat), float(lon)))
            
            print(f"Encontradas {len(coordinates)} coordenadas en {filepath}")
            return coordinates
            
        except FileNotFoundError:
            print(f"Archivo no encontrado: {filepath}")
            return []
        except Exception as e:
            print(f"Error al leer archivo: {e}")
            return []
    
    def send_from_file(self, filepath, delay=1):
        """
        Enviar coordenadas desde archivo TXT
        
        Args:
            filepath: Ruta al archivo TXT
            delay: Tiempo de espera entre envíos (segundos)
        """
        coordinates = self.parse_txt_file(filepath)
        
        if not coordinates:
            print("No hay coordenadas para enviar")
            return
        
        print(f"\nEnviando {len(coordinates)} waypoints...")
        
        for i, (lat, lon) in enumerate(coordinates, 1):
            print(f"\n[{i}/{len(coordinates)}]")
            self.send_coordinates(lat, lon)
            self.read_response()
            
            if i < len(coordinates):
                time.sleep(delay)
        
        print("\nEnvío completado")
    
    def close(self):
        """Cerrar conexión serial"""
        if self.ser and self.ser.is_open:
            self.ser.close()
            print("Conexión cerrada")

    def start(self):
        """Método de inicio de transmisión"""
        print("Iniciando la transmisión por LoRa...")

        if not self.ser or not self.ser.is_open:
            print("Puerto serial no disponible")
            return False

        try:
            self.ser.write("start\n".encode('utf-8'))
            print(f"Enviado: start")
            return True

        except Exception as e:
            print(f"Error al enviar: {e}")
            return False
        


def main():
    """Menú principal"""
    print("=" * 60)
    print("ENVÍO DE COORDENADAS GPS POR PUERTO SERIAL")
    print("=" * 60)
    
    # Configuración del puerto
    port = input("\nPuerto serial [/dev/ttyUSB0]: ").strip() or '/dev/ttyUSB0'
    baudrate_input = input("Baudrate [9600]: ").strip()
    baudrate = int(baudrate_input) if baudrate_input else 9600
    
    # Conectar
    gps = SerialGPS(port=port, baudrate=baudrate)
    
    if not gps.ser:
        return
    
    try:
        while True:
            print("\n" + "=" * 60)
            print("OPCIONES:")
            print("  1. Enviar coordenadas manualmente")
            print("  2. Cargar y enviar desde archivo TXT")
            print("  3. Escuchar puerto (recibir datos)")
            print("  4. Start")
            print("  5. Salir")
            print("=" * 60)
            
            opcion = input("\nSelecciona una opción [1-5]: ").strip()
            
            if opcion == '1':
                # Envío manual
                print("\nENVÍO MANUAL")
                try:
                    lat = float(input("Latitud: ").strip())
                    lon = float(input("Longitud: ").strip())
                    gps.send_coordinates(lat, lon)
                    gps.read_response()
                except ValueError:
                    print("Coordenadas inválidas")
            
            elif opcion == '2':
                # Cargar desde archivo
                print("\nCARGAR DESDE ARCHIVO")
                filepath = input("Ruta del archivo TXT: ").strip()
                
                if not os.path.exists(filepath):
                    print(f"Archivo no encontrado: {filepath}")
                    continue
                
                delay_input = input("Delay entre envíos en segundos [1]: ").strip()
                delay = float(delay_input) if delay_input else 1.0
                
                gps.send_from_file(filepath, delay)
            
            elif opcion == '3':
                # Escuchar puerto
                print("\nESCUCHANDO PUERTO (Ctrl+C para parar)...")
                try:
                    while True:
                        data = gps.read_response(timeout=0.5)
                        if data:
                            print(f"{data}")
                except KeyboardInterrupt:
                    print("\nDetenido")
                    
            elif opcion == '4':
                # Start
                print("\n🚀 Iniciando...")
                gps.start()

            elif opcion == '5':
                print("\n👋 Saliendo...")
                break

            

            else:
                print("Opción inválida")
    
    except KeyboardInterrupt:
        print("\n\nInterrumpido por usuario")
    finally:
        gps.close()


if __name__ == '__main__':
    main()
