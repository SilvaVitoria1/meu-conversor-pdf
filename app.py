import os
import io
import json
import pandas as pd
import pdfplumber
from flask import Flask, render_template, request, send_file, jsonify, redirect, session, url_for
from werkzeug.utils import secure_filename
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'

app = Flask(__name__)
app.secret_key = 'sua-chave-secreta-muito-forte-aqui'
app.config['UPLOAD_FOLDER'] = 'uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

CLIENT_SECRETS_FILE = 'client_secrets.json'
SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
REDIRECT_URI = 'http://127.0.0.1:5000/callback'

def processar_pdf(filepath):
    tabela_completa = []
    
    configuracoes_tabela = {
        "vertical_strategy": "text",
        "horizontal_strategy": "text",
        "intersection_x_tolerance": 1
    }

    with pdfplumber.open(filepath) as pdf:
        for pagina in pdf.pages:
            tabelas_da_pagina = pagina.extract_tables(table_settings=configuracoes_tabela)
            
            for tabela in tabelas_da_pagina:
                if tabela:
                    tabela_completa.extend(tabela)
    
    os.remove(filepath)
    
    if not tabela_completa:
        return None

    return tabela_completa

def salvar_no_sheets(credentials, data, file_name):
    try:
        service = build('sheets', 'v4', credentials=credentials)
        
        spreadsheet_body = {
            'properties': {
                'title': f'Dados Extraídos - {file_name}'
            }
        }
        spreadsheet = service.spreadsheets().create(body=spreadsheet_body).execute()
        spreadsheet_id = spreadsheet.get('spreadsheetId')
        
        df = pd.DataFrame(data)
        df = df.dropna(how='all', axis=0)
        df = df.dropna(how='all', axis=1)
        df = df.fillna('') 
        
        body = {
            'values': df.values.tolist()
        }
        service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range='A1',
            valueInputOption='RAW',
            body=body
        ).execute()
        
        return spreadsheet.get('spreadsheetUrl')
    except Exception as e:
        return f"Erro ao salvar no Google Sheets: {str(e)}"

@app.route('/')
def index():
    return render_template('visual.html')

@app.route('/converter-pdf-csv', methods=['POST'])
def converter_pdf_csv():
    if 'file' not in request.files:
        return "Nenhum arquivo enviado", 400
    file = request.files['file']
    if file.filename == '':
        return "Nenhum arquivo selecionado", 400

    if file and file.filename.endswith('.pdf'):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        try:
            todos_os_dados = processar_pdf(filepath)
            if not todos_os_dados:
                return "Nenhuma tabela encontrada no PDF", 404
            
            df = pd.DataFrame(todos_os_dados)
            df = df.dropna(how='all', axis=0)
            df = df.dropna(how='all', axis=1)

            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                df.to_excel(writer, index=False, header=False, sheet_name='Dados')
            output.seek(0)
            
            return send_file(
                output,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                as_attachment=True,
                download_name='convertido.xlsx'
            )
        except Exception as e:
            if os.path.exists(filepath):
                os.remove(filepath)
            return f"Erro no processamento: {str(e)}", 500
    else:
        return "Tipo de arquivo inválido", 400

@app.route('/converter-pdf-sheets', methods=['POST'])
def converter_pdf_sheets():
    if 'file' not in request.files:
        return "Nenhum arquivo enviado", 400
    file = request.files['file']
    if file.filename == '':
        return "Nenhum arquivo selecionado", 400

    if file and file.filename.endswith('.pdf'):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        try:
            todos_os_dados = processar_pdf(filepath)
            if not todos_os_dados:
                return "Nenhuma tabela encontrada no PDF", 404
            
            session['pdf_data'] = todos_os_dados
            session['pdf_file_name'] = filename
            
            return redirect(url_for('authorize'))
            
        except Exception as e:
            if os.path.exists(filepath):
                os.remove(filepath)
            return f"Erro no processamento: {str(e)}", 500
    else:
        return "Tipo de arquivo inválido", 400

@app.route('/authorize')
def authorize():
    flow = Flow.from_client_secrets_file(
        CLIENT_SECRETS_FILE,
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI
    )
    authorization_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true'
    )
    session['state'] = state
    return redirect(authorization_url)

@app.route('/callback')
def callback():
    state = session.get('state')
    
    flow = Flow.from_client_secrets_file(
        CLIENT_SECRETS_FILE,
        scopes=SCOPES,
        state=state,
        redirect_uri=REDIRECT_URI
    )
    
    flow.fetch_token(authorization_response=request.url)
    
    credentials = flow.credentials
    session['credentials'] = {
        'token': credentials.token,
        'refresh_token': credentials.refresh_token,
        'token_uri': credentials.token_uri,
        'client_id': credentials.client_id,
        'client_secret': credentials.client_secret,
        'scopes': credentials.scopes
    }
    
    pdf_data = session.get('pdf_data')
    pdf_file_name = session.get('pdf_file_name', 'arquivo_P_PDF')
    
    if not pdf_data:
        return "Erro: dados do PDF não encontrados na sessão.", 500
        
    creds = Credentials(**session['credentials'])
    sheet_url = salvar_no_sheets(creds, pdf_data, pdf_file_name)
    
    session.pop('pdf_data', None)
    session.pop('pdf_file_name', None)

    return f'Sucesso! <a href="{sheet_url}" target="_blank">Clique aqui para ver sua Planilha</a>'

if __name__ == '__main__':
    app.run(debug=True)