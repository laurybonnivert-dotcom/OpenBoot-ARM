ENTRY(_start)
SECTIONS {
    . = 0x40200000;
    .text : { KEEP(*(.text.start)) *(.text*) }
    .rodata : { *(.rodata*) }
    .data : { *(.data*) }
    .bss (NOLOAD) : { *(.bss*) *(COMMON) }
    .stacks (NOLOAD) : ALIGN(4096) { stack_base = .; . += 12 * 4096; }
}
