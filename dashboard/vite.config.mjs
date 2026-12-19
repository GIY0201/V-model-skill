import {defineConfig} from 'vite';
export default defineConfig({base:'./',build:{license:{fileName:"THIRD_PARTY_LICENSES.md"},assetsInlineLimit:1000000,cssCodeSplit:false, modulePreload:false, rolldownOptions:{output:{codeSplitting:false}}}});
