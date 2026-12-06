const { contextBridge } = require('electron');

contextBridge.exposeInMainWorld('electron', {
  platform: process.platform,
  userDataPath: () => require('electron').app.getPath('userData'),
  version: process.versions.electron
});
