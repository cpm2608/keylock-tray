#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="1.1.2"
PKG_NAME="keylock-tray"
OUT_DIR="${ROOT_DIR}/dist"
RPMBUILD_DIR="$(mktemp -d)"

trap 'rm -rf "${RPMBUILD_DIR}"' EXIT

mkdir -p "${OUT_DIR}"
mkdir -p "${RPMBUILD_DIR}"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}

TAR_STAGE="${RPMBUILD_DIR}/${PKG_NAME}-${VERSION}"
mkdir -p "${TAR_STAGE}"
cp -r "${ROOT_DIR}/keylock" "${ROOT_DIR}/bin" "${ROOT_DIR}/data" "${ROOT_DIR}/LICENSE" "${ROOT_DIR}/README.md" "${TAR_STAGE}/"

tar -C "${RPMBUILD_DIR}" -czf "${RPMBUILD_DIR}/SOURCES/${PKG_NAME}-${VERSION}.tar.gz" "${PKG_NAME}-${VERSION}"
cp "${ROOT_DIR}/packaging/rpm/${PKG_NAME}.spec" "${RPMBUILD_DIR}/SPECS/"

rpmbuild \
  --define "_topdir ${RPMBUILD_DIR}" \
  --define "dist %{nil}" \
  -bb "${RPMBUILD_DIR}/SPECS/${PKG_NAME}.spec"

cp "${RPMBUILD_DIR}/RPMS/noarch/"*.rpm "${OUT_DIR}/"
echo "Paquete RPM generado en: ${OUT_DIR}/"
ls -la "${OUT_DIR}/"*.rpm
