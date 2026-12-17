SUMMARY = "Backup Suite for Enigma2"
DESCRIPTION = "Plugin to create full backups of the Enigma2 image on your set-top box."
HOMEPAGE = "https://github.com/OwnerPlugins/BackupSuite"
SECTION = "base"
MAINTAINER = "Pedro Newbie <pedro.newbie@gmail.com>"

LICENSE = "GPL-3.0-only"
LIC_FILES_CHKSUM = "file://LICENSE;md5=db95b6e40dc7d26d8308b6b7375637b6"

SRC_URI = "git://github.com/OwnerPlugins/BackupSuite.git;protocol=https;branch=main"
SRCREV = "${AUTOREV}"

S = "${WORKDIR}/git"

PV = "git"
PKGV = "${GITPKGVTAG}"

inherit allarch gittag gettext python3-compileall

# Only scripts and Python: the package is the same for every box (all feed).
# Box specific tools are recommended, not required: opkg skips the ones that
# are not in the feed (ofgwrite on Dreambox, buildimage elsewhere) and the
# scripts look for them at runtime.
RDEPENDS:${PN} = " \
    bzip2 \
    mtd-utils \
    mtd-utils-ubifs \
    tar \
"

RRECOMMENDS:${PN} = " \
    zip \
    ofgwrite \
    dreambox-buildimage \
    mtd-utils-jffs2 \
"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/Extensions
    cp -a --no-preserve=ownership \
        ${S}/usr/lib/enigma2/python/Plugins/Extensions/BackupSuite \
        ${D}${libdir}/enigma2/python/Plugins/Extensions/

    # Skripte ausfuehrbar machen (im Repo sind sie 0644)
    find ${D}${libdir}/enigma2/python/Plugins/Extensions/BackupSuite \
        -name '*.sh' -exec chmod 0755 {} +
}

FILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/BackupSuite"
