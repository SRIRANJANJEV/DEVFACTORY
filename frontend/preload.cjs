const { contextBridge, app } = require('electron');

contextBridge.exposeInMainWorld('electron', {
  platform: process.platform,
  userDataPath: () => app.getPath('userData'),
  version: process.versions.electron
});
