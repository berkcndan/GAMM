const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('secici', { al: (f) => ipcRenderer.once('kaynaklar', (_, l) => f(l)), sec: (id) => ipcRenderer.send('secildi', id) });
