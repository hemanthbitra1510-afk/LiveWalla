Where the installer and updates go
==================================

The site links to /NorisVue.exe, which is the installer. Installed apps look
for updates in /downloads/.

To build both, double-click tools\build_installer.bat. Then upload what is
inside tools\dist\upload to the web root, the folder that holds index.html,
in this order:

    norisvue.com/
    +-- index.html
    +-- assets/
    +-- downloads/
    |   +-- NorisVue-build-<N>.exe  <- 1. the update itself
    |   +-- update.json             <- 3. last: tells installed apps it is there
    +-- NorisVue.exe                <- 2. the installer, for new downloads

The version shown stays 1.0. Each build gets a new number N, and installed apps
download any build higher than their own, then use it the next time they open.

Updates are signed with the key in C:\Users\<you>\.norisvue\update_key.xml on
the PC that builds them. Keep a private backup of it and never upload it or add
it to this project: without it, installed apps cannot be updated.

If the server refuses to serve .exe files, add this to .htaccess in the
web root:

    AddType application/octet-stream .exe
    <Files "*.exe">
        Require all granted
    </Files>
