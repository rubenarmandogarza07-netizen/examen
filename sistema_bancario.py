import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox
from decimal import Decimal, InvalidOperation
from datetime import datetime
import secrets


# ==========================================================
# BASE DE DATOS
# ==========================================================

class BaseDatos:
    def __init__(self, archivo="banco.db"):
        self.archivo = archivo
        self.crear_tablas()

    def conectar(self):
        return sqlite3.connect(self.archivo)

    def crear_tablas(self):
        with self.conectar() as conexion:
            cursor = conexion.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS cuentas (
                    numero TEXT PRIMARY KEY,
                    titular TEXT NOT NULL,
                    saldo REAL NOT NULL DEFAULT 0
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS movimientos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    numero_cuenta TEXT NOT NULL,
                    tipo TEXT NOT NULL,
                    importe REAL NOT NULL,
                    saldo_resultante REAL NOT NULL,
                    fecha TEXT NOT NULL,
                    FOREIGN KEY (numero_cuenta) REFERENCES cuentas(numero)
                )
            """)

    def generar_numero_cuenta(self):
        # Se comprueba que el número no exista antes de utilizarlo.
        while True:
            numero = str(secrets.randbelow(900000) + 100000)
            with self.conectar() as conexion:
                cursor = conexion.cursor()
                cursor.execute(
                    "SELECT numero FROM cuentas WHERE numero = ?", (numero,)
                )
                if cursor.fetchone() is None:
                    return numero

    def crear_cuenta(self, titular):
        numero = self.generar_numero_cuenta()
        with self.conectar() as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                "INSERT INTO cuentas (numero, titular, saldo) VALUES (?, ?, ?)",
                (numero, titular, 0.0)
            )
        return numero

    def buscar_cuenta(self, numero):
        with self.conectar() as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                "SELECT numero, titular, saldo FROM cuentas WHERE numero = ?",
                (numero,)
            )
            return cursor.fetchone()

    def obtener_movimientos(self, numero):
        with self.conectar() as conexion:
            cursor = conexion.cursor()
            cursor.execute("""
                SELECT fecha, tipo, importe, saldo_resultante
                FROM movimientos
                WHERE numero_cuenta = ?
                ORDER BY id DESC
            """, (numero,))
            return cursor.fetchall()

    def realizar_movimiento(self, numero, tipo, importe):
        # La cuenta y el movimiento se actualizan en una sola transacción.
        with self.conectar() as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                "SELECT saldo FROM cuentas WHERE numero = ?", (numero,)
            )
            cuenta = cursor.fetchone()

            if cuenta is None:
                raise ValueError("La cuenta no existe.")

            saldo_actual = Decimal(str(cuenta[0])).quantize(Decimal("0.01"))

            if tipo == "Depósito":
                nuevo_saldo = saldo_actual + importe
            else:
                if importe > saldo_actual:
                    raise ValueError("No hay saldo suficiente para realizar el retiro.")
                nuevo_saldo = saldo_actual - importe

            fecha = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

            cursor.execute(
                "UPDATE cuentas SET saldo = ? WHERE numero = ?",
                (float(nuevo_saldo), numero)
            )
            cursor.execute("""
                INSERT INTO movimientos
                (numero_cuenta, tipo, importe, saldo_resultante, fecha)
                VALUES (?, ?, ?, ?, ?)
            """, (numero, tipo, float(importe), float(nuevo_saldo), fecha))

        return nuevo_saldo


# ==========================================================
# REGLAS DEL SISTEMA BANCARIO
# ==========================================================

class Banco:
    def __init__(self, base_datos):
        self.base_datos = base_datos

    def abrir_cuenta(self, titular):
        titular = titular.strip()
        if not titular or len(titular) < 3:
            raise ValueError("Escribe el nombre completo del titular.")
        return self.base_datos.crear_cuenta(titular)

    def consultar_cuenta(self, numero):
        numero = numero.strip()
        if not numero:
            raise ValueError("Escribe un número de cuenta.")
        cuenta = self.base_datos.buscar_cuenta(numero)
        if cuenta is None:
            raise ValueError("No se encontró una cuenta con ese número.")
        return cuenta

    def validar_importe(self, texto):
        try:
            importe = Decimal(texto.strip().replace(",", "."))
        except (InvalidOperation, AttributeError):
            raise ValueError("Escribe un importe válido. Ejemplo: 250.00")

        if not importe.is_finite() or importe <= 0:
            raise ValueError("El importe debe ser mayor que cero.")

        decimales = max(0, -importe.as_tuple().exponent)
        if decimales > 2:
            raise ValueError("El importe solo puede tener dos decimales.")

        return importe.quantize(Decimal("0.01"))

    def depositar(self, numero, importe):
        return self.base_datos.realizar_movimiento(numero, "Depósito", importe)

    def retirar(self, numero, importe):
        return self.base_datos.realizar_movimiento(numero, "Retiro", importe)


# ==========================================================
# INTERFAZ GRAFICA
# ==========================================================

class AplicacionBancaria:
    def __init__(self, ventana):
        self.ventana = ventana
        self.ventana.title("Sistema bancario")
        self.ventana.geometry("900x650")
        self.ventana.minsize(780, 580)

        self.base_datos = BaseDatos()
        self.banco = Banco(self.base_datos)
        self.numero_actual = None

        self.crear_interfaz()

    def crear_interfaz(self):
        estilo = ttk.Style()
        try:
            estilo.theme_use("clam")
        except tk.TclError:
            pass

        estilo.configure("Titulo.TLabel", font=("Arial", 18, "bold"))
        estilo.configure("Subtitulo.TLabel", font=("Arial", 11, "bold"))
        estilo.configure("Saldo.TLabel", font=("Arial", 20, "bold"))
        estilo.configure("Accion.TButton", font=("Arial", 10, "bold"), padding=6)

        principal = ttk.Frame(self.ventana, padding=15)
        principal.pack(fill="both", expand=True)

        ttk.Label(
            principal, text="Operaciones bancarias", style="Titulo.TLabel"
        ).pack(anchor="w", pady=(0, 12))

        # Sección para abrir una cuenta.
        marco_cuenta = ttk.LabelFrame(
            principal, text="Abrir una cuenta", padding=10
        )
        marco_cuenta.pack(fill="x", pady=5)

        ttk.Label(marco_cuenta, text="Nombre del titular:").grid(
            row=0, column=0, sticky="w"
        )
        self.entrada_titular = ttk.Entry(marco_cuenta, width=40)
        self.entrada_titular.grid(row=1, column=0, padx=(0, 10), pady=5, sticky="ew")

        ttk.Button(
            marco_cuenta, text="Crear cuenta",
            style="Accion.TButton", command=self.crear_cuenta
        ).grid(row=1, column=1, padx=5)

        marco_cuenta.columnconfigure(0, weight=1)

        # Sección para buscar una cuenta.
        marco_busqueda = ttk.LabelFrame(
            principal, text="Consultar cuenta", padding=10
        )
        marco_busqueda.pack(fill="x", pady=5)

        ttk.Label(marco_busqueda, text="Número de cuenta:").grid(
            row=0, column=0, sticky="w"
        )
        self.entrada_numero = ttk.Entry(marco_busqueda, width=25)
        self.entrada_numero.grid(row=1, column=0, padx=(0, 10), pady=5, sticky="w")

        ttk.Button(
            marco_busqueda, text="Buscar",
            style="Accion.TButton", command=self.buscar_cuenta
        ).grid(row=1, column=1, padx=5)

        self.etiqueta_titular = ttk.Label(
            marco_busqueda, text="Titular: --"
        )
        self.etiqueta_titular.grid(row=2, column=0, columnspan=2, sticky="w", pady=4)

        # Saldo y operaciones.
        marco_operaciones = ttk.LabelFrame(
            principal, text="Operaciones", padding=10
        )
        marco_operaciones.pack(fill="x", pady=5)

        ttk.Label(marco_operaciones, text="Saldo disponible:").grid(
            row=0, column=0, sticky="w"
        )
        self.etiqueta_saldo = ttk.Label(
            marco_operaciones, text="$0.00", style="Saldo.TLabel"
        )
        self.etiqueta_saldo.grid(row=1, column=0, sticky="w", padx=(0, 30))

        ttk.Label(marco_operaciones, text="Importe (MXN):").grid(
            row=0, column=1, sticky="w"
        )
        self.entrada_importe = ttk.Entry(marco_operaciones, width=20)
        self.entrada_importe.grid(row=1, column=1, padx=5, sticky="w")

        ttk.Button(
            marco_operaciones, text="Depositar",
            style="Accion.TButton", command=self.depositar
        ).grid(row=1, column=2, padx=5)

        ttk.Button(
            marco_operaciones, text="Retirar",
            style="Accion.TButton", command=self.retirar
        ).grid(row=1, column=3, padx=5)

        # Historial de movimientos.
        marco_historial = ttk.LabelFrame(
            principal, text="Historial de movimientos", padding=10
        )
        marco_historial.pack(fill="both", expand=True, pady=5)

        columnas = ("fecha", "tipo", "importe", "saldo")
        self.tabla = ttk.Treeview(
            marco_historial, columns=columnas, show="headings", height=10
        )
        self.tabla.heading("fecha", text="Fecha y hora")
        self.tabla.heading("tipo", text="Operación")
        self.tabla.heading("importe", text="Importe (MXN)")
        self.tabla.heading("saldo", text="Saldo (MXN)")

        self.tabla.column("fecha", width=160)
        self.tabla.column("tipo", width=120)
        self.tabla.column("importe", width=140, anchor="e")
        self.tabla.column("saldo", width=140, anchor="e")

        barra = ttk.Scrollbar(
            marco_historial, orient="vertical", command=self.tabla.yview
        )
        self.tabla.configure(yscrollcommand=barra.set)
        self.tabla.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")

        self.etiqueta_estado = ttk.Label(
            principal, text="Primero crea una cuenta o busca una existente."
        )
        self.etiqueta_estado.pack(anchor="w", pady=(8, 0))

    def crear_cuenta(self):
        try:
            titular = self.entrada_titular.get()
            numero = self.banco.abrir_cuenta(titular)
            self.entrada_titular.delete(0, tk.END)
            self.entrada_numero.delete(0, tk.END)
            self.entrada_numero.insert(0, numero)
            self.cargar_cuenta(numero)
            messagebox.showinfo(
                "Cuenta creada",
                f"La cuenta se creó correctamente.\n\n"
                f"Titular: {titular.strip()}\n"
                f"Número de cuenta: {numero}\n"
                f"Saldo inicial: $0.00"
            )
            self.etiqueta_estado.config(text="Cuenta creada correctamente.")
        except ValueError as error:
            messagebox.showwarning("Dato incorrecto", str(error))
        except sqlite3.Error as error:
            messagebox.showerror("Error de base de datos", str(error))

    def buscar_cuenta(self):
        try:
            numero = self.entrada_numero.get()
            self.banco.consultar_cuenta(numero)
            self.cargar_cuenta(numero.strip())
            self.etiqueta_estado.config(text="Cuenta encontrada.")
        except ValueError as error:
            messagebox.showwarning("Consulta", str(error))
        except sqlite3.Error as error:
            messagebox.showerror("Error de base de datos", str(error))

    def cargar_cuenta(self, numero):
        cuenta = self.banco.consultar_cuenta(numero)
        self.numero_actual = cuenta[0]
        self.etiqueta_titular.config(text=f"Titular: {cuenta[1]}")
        self.etiqueta_saldo.config(text=f"${cuenta[2]:,.2f}")
        self.actualizar_historial()

    def actualizar_historial(self):
        for elemento in self.tabla.get_children():
            self.tabla.delete(elemento)

        if not self.numero_actual:
            return

        movimientos = self.base_datos.obtener_movimientos(self.numero_actual)
        for fecha, tipo, importe, saldo in movimientos:
            self.tabla.insert(
                "", tk.END,
                values=(
                    fecha,
                    tipo,
                    f"${importe:,.2f}",
                    f"${saldo:,.2f}"
                )
            )

    def procesar_operacion(self, tipo):
        if not self.numero_actual:
            messagebox.showwarning(
                "Cuenta no seleccionada",
                "Primero busca o crea una cuenta."
            )
            return

        try:
            importe = self.banco.validar_importe(self.entrada_importe.get())

            if tipo == "Depósito":
                nuevo_saldo = self.banco.depositar(self.numero_actual, importe)
            else:
                nuevo_saldo = self.banco.retirar(self.numero_actual, importe)

            self.etiqueta_saldo.config(text=f"${nuevo_saldo:,.2f}")
            self.entrada_importe.delete(0, tk.END)
            self.actualizar_historial()
            self.etiqueta_estado.config(
                text=f"{tipo} registrado correctamente."
            )
            messagebox.showinfo(
                "Operación realizada",
                f"{tipo} realizado correctamente.\n"
                f"Nuevo saldo: ${nuevo_saldo:,.2f}"
            )

        except ValueError as error:
            messagebox.showwarning("No se pudo realizar la operación", str(error))
        except sqlite3.Error as error:
            messagebox.showerror("Error de base de datos", str(error))

    def depositar(self):
        self.procesar_operacion("Depósito")

    def retirar(self):
        self.procesar_operacion("Retiro")


# ==========================================================
# INICIO DEL PROGRAMA
# ==========================================================

if __name__ == "__main__":
    ventana = tk.Tk()
    aplicacion = AplicacionBancaria(ventana)
    ventana.mainloop()
