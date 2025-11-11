document.addEventListener('DOMContentLoaded', () => {
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    const browseBtn = document.getElementById('browse-btn');
    const statusMessages = document.getElementById('status-messages');

    const showMessage = (message, isError = false) => {
        statusMessages.textContent = message;
        statusMessages.className = isError ? 'status-error' : 'status-success';
    };

    const handleFile = (file) => {
        if (file && file.type === "application/pdf") {
            showMessage(`Processando '${file.name}'...`, false);
            uploadFile(file);
        } else {
            showMessage("Erro: Por favor, selecione um arquivo .pdf", true);
        }
    };

    const uploadFile = (file) => {
        const formData = new FormData();
        formData.append('file', file);

        fetch('/converter-pdf-csv', {
            method: 'POST',
            body: formData
        })
        .then(response => {
            if (!response.ok) {
                return response.json().then(err => { throw new Error(err.error || 'Erro desconhecido'); });
            }
            if (response.headers.get('content-type').includes('sheet')) {
                return response.blob();
            }
            return response.json(); 
        })
        .then(data => {
            if (data instanceof Blob) {
                showMessage("Sucesso! Seu download começará.", false);
                const url = window.URL.createObjectURL(data);
                const a = document.createElement('a');
                a.style.display = 'none';
                a.href = url;
                a.download = 'convertido.xlsx';
                document.body.appendChild(a);
                a.click();
                window.URL.revokeObjectURL(url);
                a.remove();
            } else if (data.error) {
                showMessage(`Erro: ${data.error}`, true);
            }
        })
        .catch(error => {
            showMessage(error.message, true);
        });
    };

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('drag-over');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('drag-over');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('drag-over');
        handleFile(e.dataTransfer.files[0]);
    });

    dropZone.addEventListener('click', () => {
        fileInput.click();
    });

    browseBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        fileInput.click();
    });

    fileInput.addEventListener('change', () => {
        handleFile(fileInput.files[0]);
    });
});