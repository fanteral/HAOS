OPENVFD_R69_VERSION = 775bdf8c0f6e959a6e9de043ee6838fe947994c6
OPENVFD_R69_SITE = $(call github,Arthur-Liberman,linux_openvfd,$(OPENVFD_R69_VERSION))
OPENVFD_R69_LICENSE = GPL-2.0
OPENVFD_R69_LICENSE_FILES = LICENSE
OPENVFD_R69_MODULE_SUBDIRS = driver
define OPENVFD_R69_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D) $(TARGET_CONFIGURE_OPTS) OpenVFDService
endef

define OPENVFD_R69_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/OpenVFDService $(TARGET_DIR)/usr/bin/OpenVFDService
	$(INSTALL) -D -m 0644 $(OPENVFD_R69_PKGDIR)/openvfd.service $(TARGET_DIR)/usr/lib/systemd/system/openvfd.service
	$(INSTALL) -d $(TARGET_DIR)/usr/lib/systemd/system/multi-user.target.wants
	ln -sf ../openvfd.service $(TARGET_DIR)/usr/lib/systemd/system/multi-user.target.wants/openvfd.service
	$(INSTALL) -D -m 0755 $(OPENVFD_R69_PKGDIR)/openvfd-icons $(TARGET_DIR)/usr/libexec/openvfd-icons
	$(INSTALL) -D -m 0644 $(OPENVFD_R69_PKGDIR)/openvfd-icons.service $(TARGET_DIR)/usr/lib/systemd/system/openvfd-icons.service
	ln -sf ../openvfd-icons.service $(TARGET_DIR)/usr/lib/systemd/system/multi-user.target.wants/openvfd-icons.service
	$(INSTALL) -d $(TARGET_DIR)/usr/lib/modules-load.d
	printf "%s\n" openvfd > $(TARGET_DIR)/usr/lib/modules-load.d/openvfd-r69.conf
endef

$(eval $(kernel-module))
$(eval $(generic-package))
