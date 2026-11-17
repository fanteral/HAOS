AIC8800_R69_VERSION = 17b18a83234641f792113ebe5ccbdfef9799d702
AIC8800_R69_SITE = $(call github,friendlyarm,aic8800,$(AIC8800_R69_VERSION))
AIC8800_R69_MODULE_MAKE_OPTS = CONFIG_AIC8800_BTLPM_SUPPORT=n CONFIG_RESV_MEM_SUPPORT=n

define AIC8800_R69_INSTALL_TARGET_CMDS
	$(INSTALL) -d $(TARGET_DIR)/lib/firmware/aic
	$(INSTALL) -m 0644 $(@D)/fw/aic8800D80/* $(TARGET_DIR)/lib/firmware/aic/
	$(RM) $(TARGET_DIR)/usr/lib/modules-load.d/aic8800-r69.conf
	$(INSTALL) -D -m 0644 $(AIC8800_R69_PKGDIR)/aic8800-r69.conf $(TARGET_DIR)/usr/lib/modprobe.d/aic8800-r69.conf
	$(INSTALL) -D -m 0755 $(AIC8800_R69_PKGDIR)/aic8800-r69-load $(TARGET_DIR)/usr/libexec/aic8800-r69-load
	$(INSTALL) -D -m 0644 $(AIC8800_R69_PKGDIR)/aic8800-r69-load.service $(TARGET_DIR)/usr/lib/systemd/system/aic8800-r69-load.service
	$(INSTALL) -d $(TARGET_DIR)/usr/lib/systemd/system/multi-user.target.wants
	ln -sf ../aic8800-r69-load.service $(TARGET_DIR)/usr/lib/systemd/system/multi-user.target.wants/aic8800-r69-load.service
endef

$(eval $(kernel-module))
$(eval $(generic-package))
