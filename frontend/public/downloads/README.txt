Where the installer goes
========================

The site links to:

    /NorisVue.exe

Upload the built file to the web root on the server — the same folder that
holds index.html — so the path above resolves. It does not need to live in
this project, and keeping it out means you are not re-uploading a large binary
on every deploy.

    norisvue.com/
    +-- index.html
    +-- assets/
    +-- NorisVue.exe                <- upload here

To build it:

    cd <folder containing noris_setup.py>
    python -m PyInstaller --onefile --windowed --uac-admin --name NorisVue noris_setup.py

The result is dist\NorisVue.exe

After uploading, confirm it downloads rather than opening as text:

    https://norisvue.com/NorisVue.exe

If the server refuses to serve .exe files, add this to .htaccess in the
web root:

    AddType application/octet-stream .exe
    <Files "*.exe">
        Require all granted
    </Files>
