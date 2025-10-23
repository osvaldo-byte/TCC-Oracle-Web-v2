from fpdf import FPDF
from flask import send_file
from reportlab.lib.units import inch
import os
from pathlib import Path
from flask import  jsonify
import re
import oracledb
import socket
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from io import BytesIO, StringIO
import csv
from flask import Flask, render_template, request, session, redirect, url_for, flash, make_response
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'segredo'

from dotenv import load_dotenv
# Carrega variáveis do arquivo .env
load_dotenv()
dsn = os.getenv("ORACLE_DSN")
usuario = os.getenv("ORACLE_USER")
senha_db = os.getenv("ORACLE_PASS")

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        nuit_digitado = request.form["nuit"]
        senha_digitada = request.form["senha"]

        try:
            connection = oracledb.connect(user=usuario, password=senha_db, dsn=dsn)
            cursor = connection.cursor()

            sql = """
                SELECT * FROM usuarios
                WHERE nuit = :nuit AND senha = :senha
            """
            cursor.execute(sql, {"nuit": nuit_digitado, "senha": senha_digitada})

            resultado = cursor.fetchone()

            cursor.close()
            connection.close()

            if resultado:
                session["logado"] = True
                session["usuario"] = usuario
                session["dsn"] = dsn
                return jsonify({
                    "success": True,
                    "redirect": url_for("index")
                })
            else:
                registrar_tentativa(nuit_digitado, sucesso=False)
                return jsonify({
                    "success": False,
                    "message": "NUIT ou senha inválido."
                }), 401

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"Erro interno no login: {str(e)}"
            }), 500

    return render_template("login.html")


@app.route("/index")
def index():
    return render_template("dashboard.html")

@app.route('/check_session')
def check_session():
    """Verifica se o usuário está logado e retorna o status da sessão"""
    user = session.get("usuario")
    pwd = session.get("senha")
    host = session.get("host")

    # Verifica se as credenciais estão na sessão
    if user and pwd and host:
        return jsonify({
            'logged_in': True,
            'user': user,
            'host': host
        })
    else:
        return jsonify({
            'logged_in': False
        })


@app.route('/logout', methods=['POST'])
def logout():
    """Limpa a sessão do usuário"""
    session.clear()
    return jsonify({'success': True})

# CORREÇÃO: Rota para /oracle que estava faltando
@app.route("/oracle")
def oracle():
    return render_template("oracle_login.html")  # ou a página de login do Oracle


@app.route('/ajuda')
def ajuda():
    return render_template('ajuda.html')


def registrar_tentativa(usuario, sucesso):
    status = "sucesso" if sucesso else "falha"
    print(f"Tentativa de login do usuário '{usuario}': {status}")



@app.route("/acessoDb", methods=["POST"])
def acessoDb():
    user = request.form["user"]
    host = request.form["host"]
    pwd = request.form["senha"]

    try:
        # dsn_temp = oracledb.makedsn(host, 1521, service_name="FREE")
        dsn_temp = oracledb.makedsn(host, 1521, service_name="FREEPDB1")

        if user.upper() == "SYS":
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=oracledb.SYSDBA)
        else:
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp)

        # ✅ Armazenar informações na sessão
        session["logado"] = True
        session["usuario"] = user
        session["senha"] = pwd
        session["host"] = host

        conn.close()

        # Retorna uma resposta mais estruturada para AJAX
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({
                'success': True,
                'message': f'Login bem-sucedido para {user} em {host}',
                'user': user,
                'host': host
            })
        else:
            return render_template("index.html", mensagem=f"Login bem-sucedido para {user} em {host}")

    except oracledb.DatabaseError as e:
        erro, = e.args
        codigo_erro = erro.code if hasattr(erro, 'code') else 'Desconhecido'
        mensagem_erro = erro.message if hasattr(erro, 'message') else str(e)

        # Tratamento personalizado para alguns erros comuns
        if codigo_erro == 1017:
            mensagem_usuario = "Usuário ou senha inválidos. Verifique suas credenciais."
        elif codigo_erro == 28009:
            mensagem_usuario = "O usuário SYS requer conexão com privilégios SYSDBA ou SYSOPER."
        elif codigo_erro == 12541:
            mensagem_usuario = "Não foi possível se conectar ao listener do Oracle. Verifique o host e porta."
        elif codigo_erro == 12170:
            mensagem_usuario = "Tempo de conexão excedido. O servidor pode estar inacessível."
        else:
            mensagem_usuario = f"Ocorreu um erro ao conectar com o banco de dados: {mensagem_erro}"

        # Retorna erro estruturado para AJAX
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({
                'success': False,
                'message': mensagem_usuario,
                'error_code': codigo_erro
            }), 400
        else:
            return render_template("index.html", mensagem=mensagem_usuario)

def processar_lobs_resultados(raw_results):
    """
    Processa resultados que podem conter LOBs
    """
    processed_results = []
    for row in raw_results:
        processed_row = []
        for item in row:
            if hasattr(item, 'read'):  # É um LOB
                try:
                    processed_row.append(item.read())
                except:
                    processed_row.append('N/A')
            else:
                processed_row.append(item)
        processed_results.append(processed_row)
    return processed_results

import traceback
def processar_lobs_resultados2(rows):
    resultados = []
    for row in rows:
        if len(row) != 5:
            continue

        usuario, acao, objeto, data_hora, sql_text = row

        # Lê conteúdo de LOB se aplicável
        if hasattr(sql_text, "read"):
            try:
                sql_text = sql_text.read()
                if isinstance(sql_text, bytes):
                    sql_text = sql_text.decode('utf-8', errors='ignore')
            except Exception:
                sql_text = str(sql_text)

        # Converte e limpa campos
        usuario = str(usuario).strip() if usuario else 'N/A'
        acao = str(acao).strip() if acao else 'N/A'
        objeto = str(objeto).strip() if objeto else 'N/A'
        data_hora = str(data_hora).strip() if data_hora else 'N/A'
        sql_text = str(sql_text).strip() if sql_text else 'N/A'

        resultados.append({
            "usuario": usuario,
            "acao": acao,
            "objeto": objeto,
            "data_hora": data_hora,
            "sql_text": sql_text
        })

    return resultados

def get_db_connection(user, pwd, host):
    """Função auxiliar para estabelecer a conexão com o banco de dados."""
    dsn = oracledb.makedsn(host, 1521, service_name="FREEPDB1")
    if user.upper() == 'SYS':
        return oracledb.connect(user=user, password=pwd, dsn=dsn, mode=oracledb.SYSDBA)
    elif user.upper() == 'SYSTEM':
        try:
            return oracledb.connect(user=user, password=pwd, dsn=dsn)
        except oracledb.DatabaseError as e:
            if "ORA-28009" in str(e):
                return oracledb.connect(user=user, password=pwd, dsn=dsn, mode=oracledb.SYSDBA)
            else:
                raise
    else:
        return oracledb.connect(user=user, password=pwd, dsn=dsn)

def get_auditoria_data(filtro_usuario, filtro_operacao, data_inicio, data_fim):
    """Função para buscar os dados de auditoria com base nos filtros."""
    conn = None
    cursor = None
    try:
        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")

        conn = get_db_connection(user, pwd, host)
        cursor = conn.cursor()

        sql = """
              SELECT NVL(dbusername, os_username)                      AS usuario, \
                     action_name                                       AS acao, \
                     NVL(object_name, 'N/A')                           AS objeto, \
                     TO_CHAR(event_timestamp, 'YYYY-MM-DD HH24:MI:SS') AS data_hora, \
                     NVL(sql_text, 'N/A')                              AS sql_text
              FROM unified_audit_trail
              WHERE 1 = 1 \
              """

        filtros = []
        parametros = {}

        if filtro_usuario:
            filtros.append("NVL(dbusername, os_username) = :usuario")
            parametros["usuario"] = filtro_usuario
        if filtro_operacao:
            filtros.append("action_name = :acao")
            parametros["acao"] = filtro_operacao
        if data_inicio:
            filtros.append("event_timestamp >= TO_DATE(:data_inicio, 'YYYY-MM-DD')")
            parametros["data_inicio"] = data_inicio
        if data_fim:
            filtros.append("""
                event_timestamp <= TO_DATE(:data_fim, 'YYYY-MM-DD') 
                + INTERVAL '23' HOUR + INTERVAL '59' MINUTE + INTERVAL '59' SECOND
            """)
            parametros["data_fim"] = data_fim

        if filtros:
            sql += " AND " + " AND ".join(filtros)

        sql += " ORDER BY event_timestamp DESC"

        cursor.execute(sql, parametros)
        rows = cursor.fetchall()

        return processar_lobs_resultados2(rows)

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
@app.route('/consultas_frequentes_melhorado')
def consultas_frequentes_melhorado():
    try:
        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")

        if not all([user, pwd, host]):
            flash("Sessão expirada. Faça login novamente.", "warning")
            return redirect("/login")

        if request.args.get("limpar") == "1":
            filtro_usuario = ""
            filtro_operacao = ""
            data_inicio = ""
            data_fim = ""
        else:
            filtro_usuario = request.args.get("usuario", "").strip()
            filtro_operacao = request.args.get("operacao", "").strip()
            data_inicio = request.args.get("data_inicio", "").strip()
            data_fim = request.args.get("data_fim", "").strip()

        # Obter os dados filtrados
        resultados = get_auditoria_data(filtro_usuario, filtro_operacao, data_inicio, data_fim)

        # Obter a lista de usuários e operações para os filtros do dropdown
        todos_dados = get_auditoria_data("", "", "", "")  # Busca todos os dados para popular os filtros
        usuarios = sorted(set([r["usuario"] for r in todos_dados if r["usuario"] and r["usuario"] != "N/A"]))
        operacoes = sorted(set([r["acao"] for r in todos_dados if r["acao"] and r["acao"] != "N/A"]))

        return render_template("consultas_frequentes.html",
                               resultados=resultados,
                               usuarios_disponiveis=usuarios,
                               operacoes_disponiveis=operacoes,
                               tabela_usada="UNIFIED_AUDIT_TRAIL",
                               total_registros=len(resultados),
                               filtro_usuario=filtro_usuario,
                               filtro_operacao=filtro_operacao,
                               data_inicio=data_inicio,
                               data_fim=data_fim)

    except Exception as e:
        flash(f"Erro inesperado: {str(e)}", "danger")
        return render_template("consultas_frequentes.html",
                               resultados=[],
                               usuarios_disponiveis=[],
                               operacoes_disponiveis=[],
                               tabela_usada="ERRO",
                               total_registros=0,
                               filtro_usuario="",
                               filtro_operacao="",
                               data_inicio="",
                               data_fim="")



@app.route('/download_consultas_csv', methods=['POST'])
def download_consultas_csv():
    try:
        # Pega os filtros do formulário POST
        filtro_usuario = request.form.get("usuario", "").strip()
        filtro_operacao = request.form.get("operacao", "").strip()
        data_inicio = request.form.get("data_inicio", "").strip()
        data_fim = request.form.get("data_fim", "").strip()

        # Obtém os dados com os filtros aplicados
        resultados = get_auditoria_data(filtro_usuario, filtro_operacao, data_inicio, data_fim)

        if not resultados:
            flash("Nenhum dado encontrado com os filtros aplicados para gerar o CSV.", "warning")
            return redirect(url_for('consultas_frequentes_melhorado',
                                    usuario=filtro_usuario, operacao=filtro_operacao,
                                    data_inicio=data_inicio, data_fim=data_fim))

        si = StringIO()
        cw = csv.writer(si)

        headers = ['Usuario', 'Operacao', 'Objeto', 'Data_Hora', 'SQL_Completa']
        cw.writerow(headers)

        for row in resultados:
            cw.writerow([
                row['usuario'],
                row['acao'],
                row['objeto'],
                row['data_hora'],
                row['sql_text']
            ])

        output = si.getvalue()

        return make_response(output, 200, {
            'Content-Disposition': 'attachment; filename=auditoria_oracle.csv',
            'Content-Type': 'text/csv'
        })

    except Exception as e:
        flash(f"Erro ao gerar o arquivo CSV: {str(e)}", 'danger')
        return redirect(url_for('consultas_frequentes_melhorado',
                                usuario=request.form.get("usuario"),
                                operacao=request.form.get("operacao"),
                                data_inicio=request.form.get("data_inicio"),
                                data_fim=request.form.get("data_fim")))


@app.route('/download_consultas_pdf', methods=['POST'])
def download_consultas_pdf():
    try:
        # Pega os filtros do formulário POST
        filtro_usuario = request.form.get("usuario", "").strip()
        filtro_operacao = request.form.get("operacao", "").strip()
        data_inicio = request.form.get("data_inicio", "").strip()
        data_fim = request.form.get("data_fim", "").strip()

        # Obtém os dados com os filtros aplicados
        resultados = get_auditoria_data(filtro_usuario, filtro_operacao, data_inicio, data_fim)

        if not resultados:
            flash("Nenhum dado encontrado com os filtros aplicados para gerar o PDF.", "warning")
            return redirect(url_for('consultas_frequentes_melhorado',
                                    usuario=filtro_usuario, operacao=filtro_operacao,
                                    data_inicio=data_inicio, data_fim=data_fim))

        # Criação do PDF
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(A4),
                                rightMargin=30, leftMargin=30,
                                topMargin=30, bottomMargin=18)

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            textColor=colors.HexColor('#044b94'),
            spaceAfter=30,
            alignment=1
        )
        story = []

        title_text = "Relatório de Consultas de Auditoria"
        if filtro_usuario or filtro_operacao or data_inicio or data_fim:
            filtros_aplicados = []
            if filtro_usuario: filtros_aplicados.append(f"Usuário: {filtro_usuario}")
            if filtro_operacao: filtros_aplicados.append(f"Operação: {filtro_operacao}")
            if data_inicio: filtros_aplicados.append(f"De: {data_inicio}")
            if data_fim: filtros_aplicados.append(f"Até: {data_fim}")
            title_text += f" - Filtros: {', '.join(filtros_aplicados)}"

        story.append(Paragraph(title_text, title_style))
        data_geracao = datetime.now().strftime("%d/%m/%Y às %H:%M:%S")
        story.append(Paragraph(f"Gerado em: {data_geracao}", styles['Normal']))
        story.append(Spacer(1, 20))

        headers = ['Usuário', 'Operação', 'Objeto', 'Data/Hora', 'SQL']
        data = [headers]
        for row in resultados:
            # Limita o texto SQL para a tabela do PDF
            sql_preview = (row['sql_text'][:50] + '...') if len(row['sql_text']) > 50 else row['sql_text']
            data.append([row['usuario'], row['acao'], row['objeto'], row['data_hora'], sql_preview])

        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#044b94')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8f9fa')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#adb5bd')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#dee2e6')),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
        ]))
        story.append(table)

        doc.build(story)
        buffer.seek(0)

        return make_response(buffer.getvalue(), 200, {
            'Content-Disposition': 'attachment; filename=auditoria_oracle.pdf',
            'Content-Type': 'application/pdf'
        })

    except Exception as e:
        flash(f"Erro ao gerar o arquivo PDF: {str(e)}", 'danger')
        return redirect(url_for('consultas_frequentes_melhorado',
                                usuario=request.form.get("usuario"),
                                operacao=request.form.get("operacao"),
                                data_inicio=request.form.get("data_inicio"),
                                data_fim=request.form.get("data_fim")))


# Adicionar filtro customizado para regex match
@app.template_filter('regex_match')
def regex_match_filter(value, pattern):
    """Filtro customizado para verificar se uma string corresponde a um padrão regex"""
    if value and pattern:
        return bool(re.match(pattern, value))
    return False


@app.route('/usuarios_e_privilegios', methods=['GET', 'POST'])
def usuarios_e_privilegios():
    if not session.get("logado"):
        return redirect(url_for('login'))

    try:
        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")

        if not all([user, pwd, host]):
            return redirect(url_for('login'))

        # Conexão com o banco de dados
        dsn_temp = oracledb.makedsn(host, 1521, service_name="FREEPDB1")

        # Conexão com privilégios adequados
        if user.upper() == 'SYS':
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=oracledb.SYSDBA)
        elif user.upper() == 'SYSTEM':
            try:
                conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp)
            except oracledb.DatabaseError as e:
                if "ORA-28009" in str(e):
                    conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=oracledb.SYSDBA)
                else:
                    raise
        else:
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp)

        cursor = conn.cursor()

        # Filtros
        filtro_usuario = request.form.get("filtro_usuario", "").strip().upper()
        filtro_status = request.form.get("filtro_status", "").strip().upper()
        filtro_tipo = request.form.get("filtro_tipo", "").strip().lower()
        filtro_profile = request.form.get("filtro_profile", "").strip().upper()
        export_format = request.form.get("export_format", "").strip()

        # Consulta principal para buscar TODOS os usuários
        sql_principal = """
                        SELECT u.username,
                               u.account_status,
                               u.created,
                               u.default_tablespace,
                               u.temporary_tablespace,
                               u.profile,
                               CASE
                                   WHEN u.oracle_maintained = 'Y' THEN 'system'
                                   WHEN u.common = 'YES' THEN 'common'
                                   ELSE 'custom'
                                   END as user_type,
                               u.last_login,
                               u.lock_date,
                               u.expiry_date,
                               u.authentication_type,
                               u.password_change_date
                        FROM dba_users u
                        WHERE 1 = 1 \
                        """

        # Aplicar filtros
        params = {}
        if filtro_usuario:
            sql_principal += " AND UPPER(u.username) LIKE :filtro_usuario"
            params["filtro_usuario"] = f"%{filtro_usuario}%"

        if filtro_status:
            sql_principal += " AND UPPER(u.account_status) LIKE :filtro_status"
            params["filtro_status"] = f"%{filtro_status}%"

        if filtro_profile:
            sql_principal += " AND UPPER(u.profile) LIKE :filtro_profile"
            params["filtro_profile"] = f"%{filtro_profile}%"

        if filtro_tipo:
            if filtro_tipo == 'system':
                sql_principal += " AND u.oracle_maintained = 'Y'"
            elif filtro_tipo == 'common':
                sql_principal += " AND u.common = 'YES' AND u.oracle_maintained = 'N'"
            elif filtro_tipo == 'custom':
                sql_principal += " AND u.oracle_maintained = 'N' AND NVL(u.common, 'NO') = 'NO'"

        sql_principal += " ORDER BY u.username"

        cursor.execute(sql_principal, params)
        usuarios_info = cursor.fetchall()

        # Buscar privilégios detalhados para cada usuário
        usuarios_privilegios = {}

        for user_info in usuarios_info:
            username = user_info[0]

            # Lista para armazenar todos os privilégios do usuário
            all_privileges = []

            # Privilégios de sistema
            cursor.execute("""
                           SELECT privilege, admin_option, common, inherited
                           FROM dba_sys_privs
                           WHERE grantee = :username
                           ORDER BY privilege
                           """, {"username": username})
            sys_privs = cursor.fetchall()

            # Adicionar privilégios de sistema à lista
            for priv in sys_privs:
                privilege_text = f"SYS: {priv[0]}"
                if priv[1] == 'YES':
                    privilege_text += " (ADMIN)"
                all_privileges.append(privilege_text)

            # Roles
            cursor.execute("""
                           SELECT granted_role, admin_option, default_role, common, inherited
                           FROM dba_role_privs
                           WHERE grantee = :username
                           ORDER BY granted_role
                           """, {"username": username})
            role_privs = cursor.fetchall()

            # Adicionar roles à lista
            for role in role_privs:
                role_text = f"ROLE: {role[0]}"
                if role[1] == 'YES':
                    role_text += " (ADMIN)"
                if role[2] == 'YES':
                    role_text += " (DEFAULT)"
                all_privileges.append(role_text)

            # Privilégios de tabela
            cursor.execute("""
                           SELECT owner, table_name, privilege, grantable, common, inherited
                           FROM dba_tab_privs
                           WHERE grantee = :username
                           ORDER BY owner, table_name, privilege
                           """, {"username": username})
            tab_privs = cursor.fetchall()

            # Adicionar privilégios de tabela à lista
            for tab_priv in tab_privs:
                tab_text = f"TABLE: {tab_priv[2]} on {tab_priv[0]}.{tab_priv[1]}"
                if tab_priv[3] == 'YES':
                    tab_text += " (GRANTABLE)"
                all_privileges.append(tab_text)

            # Privilégios de objeto (outros tipos)
            cursor.execute("""
                           SELECT owner, table_name, privilege, grantable, type
                           FROM dba_tab_privs
                           WHERE grantee = :username
                             AND type != 'TABLE'
                           ORDER BY owner, table_name, privilege
                           """, {"username": username})
            obj_privs = cursor.fetchall()

            # Adicionar privilégios de objeto à lista
            for obj_priv in obj_privs:
                obj_text = f"{obj_priv[4]}: {obj_priv[2]} on {obj_priv[0]}.{obj_priv[1]}"
                if obj_priv[3] == 'YES':
                    obj_text += " (GRANTABLE)"
                all_privileges.append(obj_text)

            # Calcular dias desde a última troca de senha
            password_change_date = user_info[11]
            days_since_password = None
            if password_change_date:
                days_since_password = (datetime.now() - password_change_date).days

            # Estrutura de dados compatível com o template
            usuarios_privilegios[username] = {
                'account_status': user_info[1],
                'created': user_info[2],
                'default_tablespace': user_info[3],
                'temporary_tablespace': user_info[4],
                'profile': user_info[5],
                'user_type': user_info[6],
                'last_login': user_info[7],
                'lock_date': user_info[8],
                'expiry_date': user_info[9],
                'authentication_type': user_info[10],
                'password_change_date': password_change_date,
                'days_since_password': days_since_password,
                'privileges': all_privileges
            }

        cursor.close()
        conn.close()

        # Verificar se foi solicitada exportação
        if export_format and export_format in ['pdf', 'csv', 'excel']:
            return generate_report(usuarios_privilegios, export_format, {
                'filtro_usuario': filtro_usuario,
                'filtro_status': filtro_status,
                'filtro_tipo': filtro_tipo,
                'filtro_profile': filtro_profile
            })

        # Calcular estatísticas para o template
        total_usuarios = len(usuarios_privilegios)
        usuarios_ativos = sum(1 for user_data in usuarios_privilegios.values()
                              if user_data.get('account_status') == 'OPEN')
        usuarios_bloqueados = sum(1 for user_data in usuarios_privilegios.values()
                                  if user_data.get('account_status') == 'LOCKED')
        usuarios_expirados = sum(1 for user_data in usuarios_privilegios.values()
                                 if user_data.get('account_status', '').startswith('EXPIRED'))

        return render_template(
            "usuarios_privilegios.html",
            usuarios_privilegios=usuarios_privilegios,
            filtro_usuario=filtro_usuario,
            filtro_status=filtro_status,
            filtro_tipo=filtro_tipo,
            filtro_profile=filtro_profile,
            total_usuarios=total_usuarios,
            usuarios_ativos=usuarios_ativos,
            usuarios_bloqueados=usuarios_bloqueados,
            usuarios_expirados=usuarios_expirados
        )

    except Exception as e:
        print(f"Erro: usuarios_privilegios.html")
        print(f"Erro detalhado: {e}")
        return f"Erro: {e}"

def generate_report(usuarios_privilegios, export_format, filtros):
    """
    Gera relatórios em diferentes formatos: CSV, Excel, PDF e XML
    """
    from flask import Response
    import csv
    import io
    from datetime import datetime

    try:
        # --- CSV ---
        if export_format == 'csv':
            output = io.StringIO()
            writer = csv.writer(output, delimiter=';')

            # Tabela de usuários
            writer.writerow(["### Tabela de Usuários ###"])
            writer.writerow(['Usuário', 'Status', 'Data Criação', 'Tipo Usuário',
                             'Profile', 'Tablespace Padrão', 'Último Login', 'Total Privilégios'])
            for username, dados in usuarios_privilegios.items():
                writer.writerow([
                    username,
                    dados.get('account_status', ''),
                    dados.get('created', '').strftime('%d/%m/%Y %H:%M:%S') if dados.get('created') else '',
                    dados.get('user_type', ''),
                    dados.get('profile', ''),
                    dados.get('default_tablespace', ''),
                    dados.get('last_login', '').strftime('%d/%m/%Y %H:%M:%S') if dados.get('last_login') else '',
                    len(dados.get('privileges', []))
                ])
            writer.writerow([])

            # Tabela de privilégios
            writer.writerow(["### Tabela de Privilégios Detalhados ###"])
            writer.writerow(['Usuário', 'Privilégio'])
            for username, dados in usuarios_privilegios.items():
                for priv in dados.get('privileges', []):
                    writer.writerow([username, priv])

            output.seek(0)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f'usuarios_privilegios_{timestamp}.csv'

            return Response(output.getvalue(), mimetype='text/csv',
                            headers={'Content-Disposition': f'attachment; filename={filename}'})

        # --- Excel ---
        elif export_format == 'excel':
            try:
                from openpyxl import Workbook
                wb = Workbook()

                # Planilha Usuários
                ws1 = wb.active
                ws1.title = "Usuarios"
                ws1.append(['Usuário', 'Status', 'Data Criação', 'Tipo Usuário',
                            'Profile', 'Tablespace Padrão', 'Último Login', 'Total Privilégios'])
                for username, dados in usuarios_privilegios.items():
                    ws1.append([
                        username,
                        dados.get('account_status', ''),
                        dados.get('created', '').strftime('%d/%m/%Y %H:%M:%S') if dados.get('created') else '',
                        dados.get('user_type', ''),
                        dados.get('profile', ''),
                        dados.get('default_tablespace', ''),
                        dados.get('last_login', '').strftime('%d/%m/%Y %H:%M:%S') if dados.get('last_login') else '',
                        len(dados.get('privileges', []))
                    ])

                # Planilha Privilégios
                ws2 = wb.create_sheet(title="Privilegios")
                ws2.append(['Usuário', 'Privilégio'])
                for username, dados in usuarios_privilegios.items():
                    for priv in dados.get('privileges', []):
                        ws2.append([username, priv])

                output = io.BytesIO()
                wb.save(output)
                output.seek(0)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f'usuarios_privilegios_{timestamp}.xlsx'

                return Response(output.getvalue(),
                                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                                headers={'Content-Disposition': f'attachment; filename={filename}'})
            except ImportError:
                return generate_report(usuarios_privilegios, 'csv', filtros)

        # --- PDF ---
        elif export_format == 'pdf':
            try:
                from reportlab.lib.pagesizes import A4
                from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
                from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
                import io

                output = io.BytesIO()
                doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=20, leftMargin=20, topMargin=30, bottomMargin=30)
                styles = getSampleStyleSheet()
                normal_style = ParagraphStyle('NormalWrap', parent=styles['Normal'], fontSize=9, leading=12)
                elements = []

                elements.append(Paragraph("Relatório de Usuários e Privilégios", styles['Title']))
                elements.append(Spacer(1, 12))

                for username, dados in usuarios_privilegios.items():
                    elements.append(Paragraph(f"<b>Usuário:</b> {username}", styles['Heading2']))
                    elements.append(Paragraph(f"Status: {dados.get('account_status', '')}", normal_style))
                    elements.append(Paragraph(f"Data Criação: {dados.get('created', '').strftime('%d/%m/%Y %H:%M:%S') if dados.get('created') else ''}", normal_style))
                    elements.append(Paragraph(f"Tipo Usuário: {dados.get('user_type', '')}", normal_style))
                    elements.append(Paragraph(f"Profile: {dados.get('profile', '')}", normal_style))
                    elements.append(Paragraph(f"Tablespace Padrão: {dados.get('default_tablespace', '')}", normal_style))
                    elements.append(Paragraph(f"Último Login: {dados.get('last_login', '').strftime('%d/%m/%Y %H:%M:%S') if dados.get('last_login') else ''}", normal_style))
                    elements.append(Paragraph(f"Total Privilégios: {len(dados.get('privileges', []))}", normal_style))

                    if dados.get('privileges'):
                        elements.append(Paragraph("Privilégios Detalhados:", normal_style))
                        for priv in dados.get('privileges', []):
                            elements.append(Paragraph(f"- {priv}", normal_style))

                    elements.append(Spacer(1, 12))

                doc.build(elements)
                output.seek(0)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f'usuarios_privilegios_{timestamp}.pdf'

                return Response(output.getvalue(), mimetype='application/pdf',
                                headers={'Content-Disposition': f'attachment; filename={filename}'})
            except ImportError:
                return generate_report(usuarios_privilegios, 'csv', filtros)

        # --- XML ---
        elif export_format == 'xml':
            from xml.etree.ElementTree import Element, SubElement, tostring
            root = Element("Usuarios")
            for username, dados in usuarios_privilegios.items():
                usuario_el = SubElement(root, "Usuario")
                SubElement(usuario_el, "Nome").text = username
                SubElement(usuario_el, "Status").text = dados.get('account_status', '')
                SubElement(usuario_el, "DataCriacao").text = dados.get('created', '').strftime('%d/%m/%Y %H:%M:%S') if dados.get('created') else ''
                SubElement(usuario_el, "TipoUsuario").text = dados.get('user_type', '')
                SubElement(usuario_el, "Profile").text = dados.get('profile', '')
                SubElement(usuario_el, "TablespacePadrao").text = dados.get('default_tablespace', '')
                SubElement(usuario_el, "UltimoLogin").text = dados.get('last_login', '').strftime('%d/%m/%Y %H:%M:%S') if dados.get('last_login') else ''
                SubElement(usuario_el, "TotalPrivilegios").text = str(len(dados.get('privileges', [])))

                privs_el = SubElement(usuario_el, "Privilegios")
                for priv in dados.get('privileges', []):
                    SubElement(privs_el, "Privilegio").text = priv

            xml_bytes = tostring(root, encoding="utf-8")
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f'usuarios_privilegios_{timestamp}.xml'

            return Response(xml_bytes, mimetype='application/xml',
                            headers={'Content-Disposition': f'attachment; filename={filename}'})

        # Formato não suportado
        else:
            return generate_report(usuarios_privilegios, 'csv', filtros)

    except Exception as e:
        print(f"Erro ao gerar relatório: {e}")
        from flask import jsonify
        return jsonify({'error': f'Erro ao gerar relatório: {str(e)}'}), 500

@app.route('/tentativas_acesso')
def tentativas_acesso():
    if not session.get("logado"):
        return redirect(url_for('login'))

    try:
        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")

        if not all([user, pwd, host]):
            flash("Credenciais de conexão não encontradas. Por favor, faça login novamente.", "error")
            return redirect(url_for('login'))

        filtro_usuario = request.args.get('usuario', '').strip()
        filtro_operacao = request.args.get('operacao', '').strip()

        dsn = oracledb.makedsn(host, 1521, service_name="FREEPDB1")

        if user.upper() == "SYS":
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn, mode=oracledb.SYSDBA)
        else:
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn)

        cur = conn.cursor()

        query = """
                SELECT dbusername,
                       userhost,
                       terminal,
                       TO_CHAR(event_timestamp, 'DD/MM/YYYY HH24:MI:SS') AS data_hora,
                       return_code,
                       action_name,
                       sessionid,
                       client_program_name
                FROM audsys.unified_audit_trail
                WHERE action_name IN ('LOGON', 'LOGOFF', 'LOGOFF BY CLEANUP')
                  AND dbusername IS NOT NULL
                  AND event_timestamp >= SYSDATE - 30
                """

        params = []
        if filtro_usuario:
            query += " AND UPPER(dbusername) LIKE UPPER(:filtro_usuario)"
            params.append(f"%{filtro_usuario}%")

        if filtro_operacao:
            query += " AND action_name = :filtro_operacao"
            params.append(filtro_operacao)

        query += " ORDER BY event_timestamp DESC"

        if params:
            cur.execute(query, params)
        else:
            cur.execute(query)

        rows = cur.fetchall()
        tentativas = []

        # Inicializar contadores
        total = 0
        sucesso_count = 0
        falha_count = 0

        for row in rows:
            usuario, userhost, terminal, data_hora, retorno, acao, sess_id, programa = row

            ip_maquina = '-'
            if userhost:
                try:
                    ip_maquina = socket.gethostbyname(userhost)
                except socket.gaierror:
                    ip_maquina = userhost

            retorno_str = str(retorno) if retorno is not None else '-'

            tentativa = type('obj', (object,), {
                'usuario': usuario or 'N/A',
                'host': ip_maquina,
                'terminal': terminal or '-',
                'data_hora': data_hora or '-',
                'return_code': retorno_str,
                'action_name': acao or '-',
                'sessionid': str(sess_id) if sess_id is not None else '-',
                'programa': programa or '-'
            })()

            tentativas.append(tentativa)

            # Calcular contadores corretamente
            total += 1
            # Verificar se return_code é 0 ou '0' (sucesso)
            if retorno == 0 or retorno_str == '0':
                sucesso_count += 1
            else:
                falha_count += 1

        cur.close()
        conn.close()

        # Calcular percentuais
        percentual_sucesso = (sucesso_count / total * 100) if total > 0 else 0
        percentual_falha = (falha_count / total * 100) if total > 0 else 0

        return render_template(
            "tentativas_acesso.html",
            tentativas=tentativas,
            total=total,
            sucesso_count=sucesso_count,
            falha_count=falha_count,
            percentual_sucesso=percentual_sucesso,
            percentual_falha=percentual_falha,
            erro=None
        )

    except Exception as e:
        erro_msg = str(e).split("\n")[0]
        flash(f"Erro: {erro_msg}", "error")
        return render_template("tentativas_acesso.html",
                               tentativas=[],
                               total=0,
                               sucesso_count=0,
                               falha_count=0,
                               percentual_sucesso=0,
                               percentual_falha=0,
                               erro=erro_msg)


@app.route('/download_tentativas_pdf', methods=['POST'])
def download_tentativas_pdf():
    if not session.get("logado"):
        return redirect(url_for('login'))

    try:
        # Obter filtros dos campos hidden enviados via POST
        filtro_usuario = request.form.get('usuario', '').strip()
        filtro_operacao = request.form.get('operacao', '').strip()

        # Conexão com Oracle
        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")
        dsn = oracledb.makedsn(host, 1521, service_name="FREEPDB1")

        if user.upper() == "SYS":
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn, mode=oracledb.SYSDBA)
        else:
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn)

        cur = conn.cursor()

        # Query com filtros
        query = """
            SELECT dbusername, userhost, terminal,
                   TO_CHAR(event_timestamp, 'DD/MM/YYYY HH24:MI:SS') AS data_hora,
                   return_code, action_name, sessionid, client_program_name
            FROM audsys.unified_audit_trail
            WHERE action_name IN ('LOGON', 'LOGOFF', 'LOGOFF BY CLEANUP')
              AND dbusername IS NOT NULL
              AND event_timestamp >= SYSDATE - 30
        """
        params = []
        if filtro_usuario:
            query += " AND UPPER(dbusername) LIKE UPPER(:filtro_usuario)"
            params.append(f"%{filtro_usuario}%")
        if filtro_operacao:
            query += " AND action_name = :filtro_operacao"
            params.append(filtro_operacao)

        query += " ORDER BY event_timestamp DESC"

        if params:
            cur.execute(query, params)
        else:
            cur.execute(query)

        rows = cur.fetchall()
        cur.close()
        conn.close()

        # Criar PDF
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(A4),
                                rightMargin=30, leftMargin=30,
                                topMargin=30, bottomMargin=18)

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            textColor=colors.HexColor('#2c3e50'),
            spaceAfter=30,
            alignment=1
        )

        story = []

        # Título
        title_text = "Relatório de Tentativas de Acesso"
        if filtro_usuario or filtro_operacao:
            filtros_aplicados = []
            if filtro_usuario:
                filtros_aplicados.append(f"Usuário: {filtro_usuario}")
            if filtro_operacao:
                filtros_aplicados.append(f"Operação: {filtro_operacao}")
            title_text += f" - Filtros: {', '.join(filtros_aplicados)}"

        story.append(Paragraph(title_text, title_style))
        story.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y às %H:%M:%S')}", styles['Normal']))
        story.append(Spacer(1, 20))

        if rows:
            headers = ['Usuário', 'Host', 'Terminal', 'Data/Hora', 'Código', 'Ação', 'Sessão ID', 'Programa']
            data = [headers]

            for row in rows:
                usuario, userhost, terminal, data_hora, retorno, acao, sess_id, programa = row

                # Resolver IP
                ip_maquina = userhost
                if userhost:
                    try:
                        ip_maquina = socket.gethostbyname(userhost)
                    except socket.gaierror:
                        ip_maquina = userhost

                # Quebrar texto longo usando Paragraph
                data.append([
                    Paragraph(usuario or 'N/A', styles['Normal']),
                    Paragraph(ip_maquina or '-', styles['Normal']),
                    Paragraph(terminal or '-', styles['Normal']),
                    Paragraph(data_hora or '-', styles['Normal']),
                    Paragraph(str(retorno) if retorno is not None else '-', styles['Normal']),
                    Paragraph(acao or '-', styles['Normal']),
                    Paragraph(str(sess_id) if sess_id is not None else '-', styles['Normal']),
                    Paragraph(programa or '-', styles['Normal'])
                ])

            col_widths = [80, 90, 70, 95, 50, 70, 70, 120]
            table = Table(data, colWidths=col_widths, repeatRows=1)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 9),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('TOPPADDING', (0, 1), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8f9fa')),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#adb5bd')),
                ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#dee2e6')),
                ('LEFTPADDING', (0, 0), (-1, -1), 4),
                ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
                ('WORDWRAP', (0, 0), (-1, -1), 'LTR'),
            ]))
            story.append(table)
        else:
            story.append(Paragraph("Nenhum dado encontrado para os filtros aplicados.", styles['Normal']))

        doc.build(story)
        buffer.seek(0)

        return make_response(buffer.getvalue(), 200, {
            'Content-Disposition': 'attachment; filename="tentativas_acesso.pdf"',
            'Content-Type': 'application/pdf'
        })

    except Exception as e:
        flash(f"Erro ao gerar o arquivo PDF: {str(e)}", 'error')
        return redirect(url_for('tentativas_acesso', usuario=filtro_usuario, operacao=filtro_operacao))


@app.route('/download_tentativas_csv', methods=['POST'])
def download_tentativas_csv():
    if not session.get("logado"):
        return redirect(url_for('login'))

    try:
        filtro_usuario = request.form.get('usuario', '').strip()
        filtro_operacao = request.form.get('operacao', '').strip()

        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")
        dsn = oracledb.makedsn(host, 1521, service_name="FREEPDB1")

        if user.upper() == "SYS":
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn, mode=oracledb.SYSDBA)
        else:
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn)

        cur = conn.cursor()
        query = """
            SELECT dbusername, userhost, terminal,
                   TO_CHAR(event_timestamp, 'DD/MM/YYYY HH24:MI:SS') AS data_hora,
                   return_code, action_name, sessionid, client_program_name
            FROM audsys.unified_audit_trail
            WHERE action_name IN ('LOGON', 'LOGOFF', 'LOGOFF BY CLEANUP')
              AND dbusername IS NOT NULL
              AND event_timestamp >= SYSDATE - 30
        """
        params = []
        if filtro_usuario:
            query += " AND UPPER(dbusername) LIKE UPPER(:filtro_usuario)"
            params.append(f"%{filtro_usuario}%")
        if filtro_operacao:
            query += " AND action_name = :filtro_operacao"
            params.append(filtro_operacao)

        query += " ORDER BY event_timestamp DESC"

        if params:
            cur.execute(query, params)
        else:
            cur.execute(query)

        rows = cur.fetchall()
        cur.close()
        conn.close()

        # Criar CSV
        si = StringIO()
        cw = csv.writer(si, delimiter=';', quotechar='"', quoting=csv.QUOTE_ALL)

        headers = ['Usuario', 'Host', 'Terminal', 'Data_Hora', 'Codigo', 'Acao', 'Sessao_ID', 'Programa']
        cw.writerow(headers)

        for row in rows:
            usuario, userhost, terminal, data_hora, retorno, acao, sess_id, programa = row

            ip_maquina = userhost
            if userhost:
                try:
                    ip_maquina = socket.gethostbyname(userhost)
                except socket.gaierror:
                    ip_maquina = userhost

            usuario_clean = (usuario or 'N/A').replace(';', ',').replace('"', "'")
            host_clean = (ip_maquina or '-').replace(';', ',').replace('"', "'")
            terminal_clean = (terminal or '-').replace(';', ',').replace('"', "'")
            data_hora_clean = (data_hora or '-').replace(';', ',').replace('"', "'")
            codigo_clean = str(retorno) if retorno is not None else '-'
            acao_clean = (acao or '-').replace(';', ',').replace('"', "'")
            sessao_clean = str(sess_id) if sess_id is not None else '-'
            programa_clean = (programa or '-').replace(';', ',').replace('"', "'")

            cw.writerow([
                usuario_clean, host_clean, terminal_clean, data_hora_clean,
                codigo_clean, acao_clean, sessao_clean, programa_clean
            ])

        output = si.getvalue()
        response = make_response(output)
        response.headers["Content-Disposition"] = 'attachment; filename="tentativas_acesso.csv"'
        response.headers["Content-type"] = "text/csv; charset=utf-8"

        return response

    except Exception as e:
        flash(f"Erro ao gerar o arquivo CSV: {str(e)}", 'error')
        return redirect(url_for('tentativas_acesso', usuario=filtro_usuario, operacao=filtro_operacao))

# Função auxiliar para verificar privilégios do usuário
def verificar_privilegios_usuario(user, pwd, host):
    """
    Verifica se o usuário tem privilégios para acessar as tabelas de auditoria
    """
    try:
        dsn = oracledb.makedsn(host, 1521, service_name="free")

        # Tentar diferentes modos de conexão
        conn = None
        if user.upper() == 'SYS':
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn, mode=oracledb.SYSDBA)
        elif user.upper() == 'SYSTEM':
            try:
                conn = oracledb.connect(user=user, password=pwd, dsn=dsn)
            except:
                conn = oracledb.connect(user=user, password=pwd, dsn=dsn, mode=oracledb.SYSDBA)
        else:
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn)

        cursor = conn.cursor()

        # Verificar acesso às tabelas de auditoria
        tabelas_auditoria = ['UNIFIED_AUDIT_TRAIL', 'DBA_AUDIT_TRAIL', 'USER_AUDIT_TRAIL']
        tabelas_acessiveis = []

        for tabela in tabelas_auditoria:
            try:
                cursor.execute(f"SELECT COUNT(*) FROM {tabela} WHERE rownum = 1")
                cursor.fetchone()
                tabelas_acessiveis.append(tabela)
            except:
                pass

        cursor.close()
        conn.close()

        return tabelas_acessiveis

    except Exception as e:
        print(f"Erro ao verificar privilégios: {e}")
        return []


@app.route('/exportar_logs')
def exportar_logs():
    if not session.get("logado"):
        return redirect(url_for("login"))

    try:
        # Obter dados da sessão
        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")

        if not all([user, pwd, host]):
            return redirect(url_for('login'))

        # Conectar ao Oracle
        dsn_temp = oracledb.makedsn(host, 1521, service_name="free")
        conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp)
        cursor = conn.cursor()

        # Consultar os logs
        cursor.execute("""
            SELECT TO_CHAR(timestamp, 'YYYY-MM-DD HH24:MI:SS') as data,
                   db_user,
                   action_name,
                   obj_name,
                   sql_text
            FROM dba_audit_trail
            ORDER BY timestamp DESC FETCH FIRST 50 ROWS ONLY
        """)
        logs = cursor.fetchall()
        cursor.close()
        conn.close()

        # Criar diretório 'static' se não existir
        base_dir = os.path.dirname(os.path.abspath(__file__))
        pasta_static = os.path.join(base_dir, "static")
        os.makedirs(pasta_static, exist_ok=True)

        # Criar PDF
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Arial", size=12)
        pdf.cell(200, 10, "Relatório de Logs - Oracle", ln=True, align='C')
        pdf.ln(10)

        for log in logs:
            linha = f"Data: {log[0]} | Usuário: {log[1]} | Ação: {log[2]} | Objeto: {log[3]}"
            pdf.multi_cell(0, 10, linha)
            if log[4]:
                pdf.set_font("Arial", size=10)
                pdf.multi_cell(0, 10, f"SQL: {log[4]}")
                pdf.set_font("Arial", size=12)
            pdf.ln(5)

        # Caminho completo do PDF
        caminho_pdf = os.path.join(pasta_static, "relatorio_logs_oracle.pdf")
        pdf.output(caminho_pdf)

        # Retornar arquivo para download
        return send_file(caminho_pdf, as_attachment=True)

    except Exception as e:
        return f"Erro ao exportar logs: {e}"


# @app.route('/analise_logs')
# def analise_logs():
#     if not session.get("logado"):
#         return redirect(url_for("login"))
#
#     try:
#         user = session.get("usuario")
#         pwd = session.get("senha")
#         host = session.get("host")
#
#         if not all([user, pwd, host]):
#             return redirect(url_for('login'))
#
#         dsn_temp = oracledb.makedsn(host, 1521, service_name="FREE")
#         conn_mode = oracledb.SYSDBA if user.upper() == "SYS" else None
#         conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=conn_mode) if conn_mode else oracledb.connect(user=user, password=pwd, dsn=dsn_temp)
#         cursor = conn.cursor()
#
#         cursor.execute("""
#             SELECT
#                 l.group#,
#                 l.thread#,
#                 l.sequence#,
#                 l.bytes/1024/1024 as size_mb,
#                 l.members,
#                 l.archived,
#                 l.status,
#                 lf.member as log_file_path,
#                 TO_CHAR(l.first_change#),
#                 TO_CHAR(l.next_change#),
#                 TO_CHAR(l.first_time, 'YYYY-MM-DD HH24:MI:SS'),
#                 TO_CHAR(l.next_time, 'YYYY-MM-DD HH24:MI:SS')
#             FROM v$log l
#             JOIN v$logfile lf ON l.group# = lf.group#
#             ORDER BY l.group#, lf.member
#         """)
#         redo_logs = cursor.fetchall()
#
#         cursor.execute("""
#             SELECT
#                 sequence#,
#                 TO_CHAR(first_change#),
#                 TO_CHAR(next_change#),
#                 TO_CHAR(first_time, 'YYYY-MM-DD HH24:MI:SS'),
#                 TO_CHAR(next_time, 'YYYY-MM-DD HH24:MI:SS'),
#                 archived,
#                 applied,
#                 name
#             FROM v$archived_log
#             WHERE dest_id = 1
#             ORDER BY sequence# DESC
#             FETCH FIRST 20 ROWS ONLY
#         """)
#         archived_logs = cursor.fetchall()
#
#         cursor.close()
#         conn.close()
#
#         return render_template("analise_logs.html",
#                                redo_logs=redo_logs,
#                                archived_logs=archived_logs)
#
#     except oracledb.DatabaseError as e:
#         erro, = e.args
#         if erro.code == 28009:
#             return "Erro: Conexão como SYS deve ser feita como SYSDBA.", 403
#         return f"Erro ao buscar logs: {erro.message}", 500

# @app.route('/analise_logs')
# def analise_logs():
#     if not session.get("logado"):
#         return redirect(url_for("login"))
#
#     try:
#         user = session.get("usuario")
#         pwd = session.get("senha")
#         host = session.get("host")
#
#         if not all([user, pwd, host]):
#             return redirect(url_for('login'))
#
#         dsn_temp = oracledb.makedsn(host, 1521, service_name="FREE")
#         conn_mode = oracledb.SYSDBA if user.upper() == "SYS" else None
#         conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp,
#                                 mode=conn_mode) if conn_mode else oracledb.connect(user=user, password=pwd,
#                                                                                    dsn=dsn_temp)
#         cursor = conn.cursor()
#
#         cursor.execute("""
#             SELECT
#                 l.group#,
#                 l.thread#,
#                 l.sequence#,
#                 l.bytes/1024/1024 as size_mb,
#                 l.members,
#                 l.archived,
#                 l.status,
#                 lf.member as log_file_path,
#                 TO_CHAR(l.first_change#),
#                 TO_CHAR(l.next_change#),
#                 TO_CHAR(l.first_time, 'YYYY-MM-DD HH24:MI:SS'),
#                 TO_CHAR(l.next_time, 'YYYY-MM-DD HH24:MI:SS')
#             FROM v$log l
#             JOIN v$logfile lf ON l.group# = lf.group#
#             ORDER BY l.group#, lf.member
#         """)
#         redo_logs = cursor.fetchall()
#
#         cursor.execute("""
#             SELECT
#                 sequence#,
#                 TO_CHAR(first_change#),
#                 TO_CHAR(next_change#),
#                 TO_CHAR(first_time, 'YYYY-MM-DD HH24:MI:SS'),
#                 TO_CHAR(next_time, 'YYYY-MM-DD HH24:MI:SS'),
#                 archived,
#                 applied,
#                 name,
#                 blocks * block_size / 1024 / 1024 as size_mb
#             FROM v$archived_log
#             WHERE dest_id = 1
#             ORDER BY sequence# DESC
#             FETCH FIRST 20 ROWS ONLY
#         """)
#         archived_logs = cursor.fetchall()
#
#         # Calcular tamanho total dos redo logs ativos
#         total_size = 0.0
#         for log in redo_logs:
#             if log[3]:  # size_mb está na posição 3
#                 total_size += float(log[3])
#
#         # Adicionar tamanho dos logs arquivados
#         for log in archived_logs:
#             if log[8]:  # size_mb está na posição 8
#                 total_size += float(log[8])
#
#         cursor.close()
#         conn.close()
#
#         return render_template("analise_logs.html",
#                                redo_logs=redo_logs,
#                                archived_logs=archived_logs,
#                                total_size=total_size)
#
#     except oracledb.DatabaseError as e:
#         erro, = e.args
#         if erro.code == 28009:
#             return "Erro: Conexão como SYS deve ser feita como SYSDBA.", 403
#         return f"Erro ao buscar logs: {erro.message}", 500

@app.route('/analise_logs')
def analise_logs():
    if not session.get("logado"):
        return redirect(url_for("login"))

    try:
        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")

        if not all([user, pwd, host]):
            return redirect(url_for('login'))

        dsn_temp = oracledb.makedsn(host, 1521, service_name="FREE")
        conn_mode = oracledb.SYSDBA if user.upper() == "SYS" else None
        conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp,
                                mode=conn_mode) if conn_mode else oracledb.connect(user=user, password=pwd,
                                                                                   dsn=dsn_temp)
        cursor = conn.cursor()

        # Buscar todos os redo logs ativos
        cursor.execute("""
            SELECT
                l.group#,
                l.thread#,
                l.sequence#,
                l.bytes/1024/1024 as size_mb,
                l.members,
                l.archived,
                l.status,
                lf.member as log_file_path,
                TO_CHAR(l.first_change#),
                TO_CHAR(l.next_change#),
                TO_CHAR(l.first_time, 'YYYY-MM-DD HH24:MI:SS'),
                TO_CHAR(l.next_time, 'YYYY-MM-DD HH24:MI:SS')
            FROM v$log l
            JOIN v$logfile lf ON l.group# = lf.group#
            ORDER BY l.group#, lf.member
        """)
        redo_logs = cursor.fetchall()

        # Buscar logs arquivados com tamanho
        cursor.execute("""
            SELECT
                sequence#,
                TO_CHAR(first_change#),
                TO_CHAR(next_change#),
                TO_CHAR(first_time, 'YYYY-MM-DD HH24:MI:SS'),
                TO_CHAR(next_time, 'YYYY-MM-DD HH24:MI:SS'),
                archived,
                applied,
                name,
                blocks * block_size / 1024 / 1024 as size_mb
            FROM v$archived_log
            WHERE dest_id = 1
            ORDER BY sequence# DESC
            FETCH FIRST 20 ROWS ONLY
        """)
        archived_logs = cursor.fetchall()

        # Calcular tamanho total dos redo logs ativos
        total_size = 0.0
        for log in redo_logs:
            if log[3]:  # size_mb está na posição 3
                total_size += float(log[3])

        # Adicionar tamanho dos logs arquivados
        for log in archived_logs:
            if log[8]:  # size_mb está na posição 8
                total_size += float(log[8])

        cursor.close()
        conn.close()

        return render_template("analise_logs.html",
                               redo_logs=redo_logs,
                               archived_logs=archived_logs,
                               total_size=total_size)

    except oracledb.DatabaseError as e:
        erro, = e.args
        if erro.code == 28009:
            return "Erro: Conexão como SYS deve ser feita como SYSDBA.", 403
        return f"Erro ao buscar logs: {erro.message}", 500

@app.route('/api/redo_logs/<path:log_file>/<int:group>')
def api_redo_logs(log_file, group):
    if not session.get("logado"):
        return jsonify({"error": "Não autenticado"}), 401

    try:
        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")

        if not all([user, pwd, host]):
            return jsonify({"error": "Sessão expirada"}), 401

        dsn_temp = oracledb.makedsn(host, 1521, service_name="free")

        # Conexão
        if user.upper() == 'SYS':
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=oracledb.SYSDBA)
        else:
            try:
                conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp)
            except oracledb.DatabaseError as e:
                if "ORA-28009" in str(e):
                    conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=oracledb.SYSDBA)
                else:
                    raise

        cursor = conn.cursor()

        try:
            cursor.execute("BEGIN DBMS_LOGMNR.END_LOGMNR; END;")
        except:
            pass

        # Corrigir o caminho do arquivo se necessário
        corrected_log_file = log_file
        if not corrected_log_file.startswith('/'):
            corrected_log_file = '/' + corrected_log_file

        # Primeiro, verificar se o arquivo existe consultando v$logfile
        cursor.execute("""
            SELECT lf.member, lg.status 
            FROM v$logfile lf
            JOIN v$log lg ON lf.group# = lg.group#
            WHERE lf.group# = :group_num
        """, group_num=group)

        log_files = cursor.fetchall()

        if not log_files:
            cursor.close()
            conn.close()
            return jsonify({"error": f"Nenhum arquivo encontrado para o grupo {group}"}), 404

        # Usar o caminho correto do arquivo encontrado no v$logfile
        actual_log_file = None
        for log_info in log_files:
            # Comparar apenas o nome do arquivo, não o caminho completo
            if log_info[0].endswith(corrected_log_file.split('/')[-1]):
                actual_log_file = log_info[0]
                break

        if not actual_log_file:
            # Se não encontrar correspondência exata, usar o primeiro arquivo do grupo
            actual_log_file = log_files[0][0]

        # Adiciona o arquivo de log encontrado
        cursor.execute("""
            BEGIN
              DBMS_LOGMNR.ADD_LOGFILE(
                LOGFILENAME => :log_file,
                OPTIONS     => DBMS_LOGMNR.NEW
              );
            END;""", log_file=actual_log_file)

        cursor.execute("""
            BEGIN
              DBMS_LOGMNR.START_LOGMNR(
                OPTIONS => DBMS_LOGMNR.DICT_FROM_ONLINE_CATALOG
              );
            END;""")

        cursor.execute("""
            SELECT
              TO_CHAR(timestamp, 'YYYY-MM-DD HH24:MI:SS') AS ts,
              scn,
              username,
              operation,
              table_name,
              sql_redo
            FROM v$logmnr_contents
            WHERE operation IN ('INSERT', 'UPDATE', 'DELETE', 'DDL')
            ORDER BY scn, timestamp
        """)
        rows = cursor.fetchall()

        result = []
        for r in rows:
            result.append({
                "ts": r[0],
                "scn": r[1],
                "user": r[2],
                "operation": r[3],
                "object_name": r[4],
                "sql_text": r[5]
            })

        cursor.execute("BEGIN DBMS_LOGMNR.END_LOGMNR; END;")
        cursor.close()
        conn.close()

        return jsonify(result)

    except Exception as e:
        import traceback
        traceback.print_exc()
        try:
            cursor.execute("BEGIN DBMS_LOGMNR.END_LOGMNR; END;")
            cursor.close()
            conn.close()
        except:
            pass
        return jsonify({"error": f"Erro ao ler redo log: {e}"}), 500

@app.route('/ler_redo_log')
def ler_redo_log():
    if not session.get("logado"):
        return redirect(url_for("login"))

    log_file = request.args.get('log_file')
    group_num = request.args.get('group')

    if not log_file:
        return "Arquivo de log não especificado", 400

    user = session.get("usuario")
    pwd = session.get("senha")
    host = session.get("host")

    if not all([user, pwd, host]):
        return redirect(url_for('login'))

    try:
        dsn_temp = oracledb.makedsn(host, 1521, service_name="FREEPDB1")
        conn_mode = oracledb.SYSDBA if user.upper() == "SYS" else None
        conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=conn_mode) if conn_mode else oracledb.connect(user=user, password=pwd, dsn=dsn_temp)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT 
                lf.group#,
                lf.member,
                lg.status,
                lg.bytes/1024/1024 as size_mb,
                lg.sequence#,
                lg.first_change#,
                lg.next_change#,
                CASE 
                    WHEN lg.status = 'CURRENT' THEN 'ATUAL'
                    WHEN lg.status = 'ACTIVE' THEN 'ATIVO'
                    WHEN lg.status = 'INACTIVE' THEN 'INATIVO'
                    ELSE lg.status
                END as status_pt
            FROM v$logfile lf
            JOIN v$log lg ON lf.group# = lg.group#
            ORDER BY lf.group#, lf.member
        """)
        all_redo_logs = cursor.fetchall()

        try:
            cursor.execute("BEGIN DBMS_LOGMNR.END_LOGMNR; END;")
        except:
            pass

        first_file = True
        added_logs = []

        for log_info in all_redo_logs:
            log_path = log_info[1]
            if not log_path.startswith('/'):
                log_path = '/' + log_path

            try:
                add_type = "NEW" if first_file else "ADDFILE"
                cursor.execute(f"""
                    BEGIN
                      DBMS_LOGMNR.ADD_LOGFILE(
                        LOGFILENAME => :log_file,
                        OPTIONS     => DBMS_LOGMNR.{add_type}
                      );
                    END;""", log_file=log_path)
                first_file = False
                added_logs.append(log_path)
            except Exception as e:
                print(f"Erro ao adicionar {log_info[1]}: {e}")
                continue

        cursor.execute("""
            BEGIN
              DBMS_LOGMNR.START_LOGMNR(
                OPTIONS => DBMS_LOGMNR.DICT_FROM_ONLINE_CATALOG
              );
            END;""")

        cursor.execute("""
            SELECT
              TO_CHAR(timestamp, 'YYYY-MM-DD HH24:MI:SS') AS timestamp,
              scn,
              username,
              operation,
              table_name,
              sql_redo,
              sql_undo,
              seg_owner,
              seg_name,
              seg_type,
              rollback,
              row_id
            FROM v$logmnr_contents
            WHERE operation IN ('INSERT', 'UPDATE', 'DELETE', 'DDL')
            ORDER BY scn, timestamp
        """)
        log_contents = cursor.fetchall()

        cursor.execute("""
            SELECT 
                COUNT(*) as total_operations,
                COUNT(DISTINCT username),
                COUNT(DISTINCT table_name),
                MIN(scn),
                MAX(scn),
                MIN(timestamp),
                MAX(timestamp)
            FROM v$logmnr_contents
        """)
        stats = cursor.fetchone()

        cursor.execute("""
            SELECT 
                operation,
                COUNT(*) as count
            FROM v$logmnr_contents
            GROUP BY operation
            ORDER BY count DESC
        """)
        operations_stats = cursor.fetchall()

        cursor.execute("BEGIN DBMS_LOGMNR.END_LOGMNR; END;")
        cursor.close()
        conn.close()

        return render_template(
            "ler_redo_log.html",
            log_contents=log_contents,
            log_file=log_file,
            group_num=group_num,
            all_redo_logs=all_redo_logs,
            added_logs=added_logs,
            stats=stats,
            operations_stats=operations_stats,
            total_logs_processed=len(added_logs)
        )

    except oracledb.DatabaseError as e:
        try:
            cursor.execute("BEGIN DBMS_LOGMNR.END_LOGMNR; END;")
            cursor.close()
            conn.close()
        except:
            pass
        erro, = e.args
        if erro.code == 28009:
            return "Erro: conexão como SYS requer SYSDBA.", 403
        return f"Erro ao ler redo log: {erro.message}", 500


# Rota adicional para listar todos os redo logs disponíveis
@app.route('/listar_redo_logs')
def listar_redo_logs():
    if not session.get("logado"):
        return redirect(url_for("login"))

    try:
        user = session.get("usuario")
        pwd = session.get("senha")
        host = session.get("host")

        if not all([user, pwd, host]):
            return redirect(url_for('login'))

        dsn_temp = oracledb.makedsn(host, 1521, service_name="FREEPDB1")

        # Conectar com privilégios apropriados
        if user.upper() in ['SYS', 'SYSTEM']:
            if user.upper() == 'SYS':
                conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=oracledb.SYSDBA)
            else:
                try:
                    conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp)
                except oracledb.DatabaseError as e:
                    if "ORA-28009" in str(e):
                        conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=oracledb.SYSDBA)
                    else:
                        raise
        else:
            conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp)

        cursor = conn.cursor()

        # Consulta completa dos redo logs
        cursor.execute("""
            SELECT 
                lf.group#,
                lf.member,
                lg.status,
                lg.bytes/1024/1024 as size_mb,
                lg.sequence#,
                lg.first_change# as first_scn,
                lg.next_change# as next_scn,
                lg.archived,
                TO_CHAR(lg.first_time, 'YYYY-MM-DD HH24:MI:SS') as first_time,
                CASE 
                    WHEN lg.status = 'CURRENT' THEN 'ATUAL - Em uso'
                    WHEN lg.status = 'ACTIVE' THEN 'ATIVO - Necessário para recovery'
                    WHEN lg.status = 'INACTIVE' THEN 'INATIVO - Pode ser reutilizado'
                    ELSE lg.status
                END as status_description
            FROM v$logfile lf
            JOIN v$log lg ON lf.group# = lg.group#
            ORDER BY lg.sequence# DESC, lf.group#, lf.member
        """)
        redo_logs = cursor.fetchall()

        # Estatísticas gerais
        cursor.execute("""
            SELECT 
                COUNT(DISTINCT lf.group#) as total_groups,
                COUNT(lf.member) as total_files,
                ROUND(SUM(lg.bytes)/1024/1024, 2) as total_size_mb,
                MIN(lg.sequence#) as min_sequence,
                MAX(lg.sequence#) as max_sequence
            FROM v$logfile lf
            JOIN v$log lg ON lf.group# = lg.group#
        """)
        redo_stats = cursor.fetchone()

        cursor.close()
        conn.close()

        return render_template(
            "listar_redo_logs.html",
            redo_logs=redo_logs,
            redo_stats=redo_stats
        )

    except Exception as e:
        return f"Erro ao listar redo logs: {e}", 500

@app.route('/download_log_pdf')
def download_log_pdf():
    if not session.get("logado"):
        return redirect(url_for("login"))

    log_file = request.args.get('log_file')
    group_num = request.args.get('group')

    if not log_file:
        return "Arquivo de log não especificado", 400

    try:
        user, pwd, host = map(session.get, ("usuario", "senha", "host"))
        if not all([user, pwd, host]):
            return redirect(url_for('login'))

        dsn_temp = oracledb.makedsn(host, 1521, service_name="FREE")

        # Tratamento para SYS com SYSDBA
        conn_mode = oracledb.SYSDBA if user.upper() == "SYS" else None
        conn = oracledb.connect(user=user, password=pwd, dsn=dsn_temp, mode=conn_mode) if conn_mode else oracledb.connect(user=user, password=pwd, dsn=dsn_temp)

        with conn.cursor() as cursor:
            # Encerra sessões anteriores do LogMiner
            try:
                cursor.execute("BEGIN DBMS_LOGMNR.END_LOGMNR; END;")
            except:
                pass

            cursor.execute("""
                BEGIN
                  DBMS_LOGMNR.ADD_LOGFILE(LOGFILENAME => :lf, OPTIONS => DBMS_LOGMNR.NEW);
                END;""", lf=log_file)

            cursor.execute("""
                BEGIN
                  DBMS_LOGMNR.START_LOGMNR(OPTIONS => DBMS_LOGMNR.DICT_FROM_ONLINE_CATALOG);
                END;""")

            cursor.execute("""
                SELECT TO_CHAR(timestamp,'YYYY-MM-DD HH24:MI:SS'), scn,
                       username, operation, table_name,
                       sql_redo, sql_undo
                FROM   v$logmnr_contents
                WHERE  operation IN ('INSERT', 'UPDATE', 'DELETE', 'DDL')
                ORDER  BY scn
            """)
            log_data = cursor.fetchall()

            cursor.execute("BEGIN DBMS_LOGMNR.END_LOGMNR; END;")
        conn.close()

        # --- Gerar PDF ---
        static_dir = Path(__file__).with_suffix('').parent / 'static'
        static_dir.mkdir(exist_ok=True)

        filename = f"redo_log_{group_num}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
        caminho_pdf = static_dir / filename

        doc = SimpleDocTemplate(str(caminho_pdf), pagesize=A4)
        styles = getSampleStyleSheet()
        story = []

        story.append(Paragraph(f"Redo Log – Grupo {group_num}", styles['Title']))
        story.append(Paragraph(f"Arquivo: {log_file}", styles['Normal']))
        story.append(Paragraph(f"Gerado em: {datetime.now():%Y-%m-%d %H:%M:%S}", styles['Normal']))
        story.append(Spacer(1, 18))

        if log_data:
            headers = ['Timestamp', 'SCN', 'Usuário', 'Operação', 'Tabela']
            rows = [[r[0], r[1], r[2] or '', r[3], r[4] or ''] for r in log_data]
            table = Table([headers] + rows,
                          colWidths=[2.2 * inch, 1.3 * inch, 1.6 * inch, 1.1 * inch, 2 * inch])
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.black)
            ]))
            story.append(table)
        else:
            story.append(Paragraph("Nenhum registro encontrado no redo log.", styles['Normal']))

        doc.build(story)

        return send_file(
            str(caminho_pdf),
            as_attachment=True,
            download_name=filename,
            mimetype='application/pdf'
        )

    except oracledb.DatabaseError as e:
        erro, = e.args
        if erro.code == 28009:
            return "Erro: conexão como SYS deve ser feita como SYSDBA.", 403
        return f"Erro ao gerar PDF: {erro.message}", 500

    except Exception as e:
        return f"Erro inesperado: {e}", 500


@app.route('/cadastra', methods=['GET', 'POST'])
def cadastra():
    return render_template('cadastro.html')


@app.route('/cadastrado', methods=['GET', 'POST'])
def cadastrado():
    return render_template('cadastrado.html')


@app.route('/recuperar-senha', methods=['GET', 'POST'])
def recuperar_senha():
    if request.method == 'POST':
        nuit = request.form.get('nuit')
        if nuit == '123456789':
            flash('Link de recuperação enviado para o email associado.', 'success')
        else:
            flash('NUIT não encontrado. Tente novamente.', 'error')
        return redirect(url_for('recuperar_senha'))
    return render_template('recuperar_senha.html')



@app.route('/cadastrar', methods=['GET', 'POST'])
def cadastrar():
    connection = oracledb.connect(user=usuario, password=senha_db, dsn=dsn)
    cursor = connection.cursor()
    if request.method == 'POST':
        nuit = request.form['nuit']
        nome = request.form['nome']
        apelido = request.form['apelido']
        idade = request.form['idade']
        nacionalidade = request.form['nacionalidade']
        proviniencia = request.form['proviniencia']
        cargo = request.form['cargo']
        senha = request.form['senha']

        try:
            cursor = connection.cursor()
            sql = """
                INSERT INTO usuarios (NUIT, NOME, APELIDO, IDADE, NACIONALIDADE, PROVINIENCIA, CARGO_OU_STATUS, SENHA)
                VALUES (:nuit, :nome, :apelido, :idade, :nacionalidade, :proviniencia, :cargo, :senha)
            """
            cursor.execute(sql, {
                "nuit": nuit,
                "nome": nome,
                "apelido": apelido,
                "idade": int(idade),
                "nacionalidade": nacionalidade,
                "proviniencia": proviniencia,
                "cargo": cargo,
                "senha": senha
            })
            connection.commit()
            flash("Usuário cadastrado com sucesso!", "success")
            return redirect(url_for('cadastrado'))
        except Exception as e:
            flash(f"Erro ao cadastrar usuário: {e}", "error")
            return redirect(url_for('cadastrar'))

    # Se GET, renderiza o formulário
    return render_template('cadastro.html')

if __name__ == '__main__':
    app.run(debug=True)
