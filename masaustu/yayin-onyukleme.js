const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('yayin', { al: (f) => ipcRenderer.on('isaret', (_, m) => f(m)), yolla: (ne, x = {}) => ipcRenderer.send('yayin', { ne, ...x }) });
