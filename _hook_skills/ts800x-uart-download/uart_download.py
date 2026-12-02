#!/usr/bin/env python3
"""
TS800X UART Bootloader Download Tool

通过串口使用 TS800X 芯片内 bootloader 协议下载固件。
与 ts800x-flash (JLink) 互补：JLink 需要调试器，UART 只需要串口线。

用法:
  python uart_download.py --list
  python uart_download.py --firmware firmware.hex --chip TS8001 --port COM3 --erase
"""

import argparse
import struct
import sys
import time
import datetime
import os

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    print("错误: 需要安装 pyserial: pip install pyserial")
    sys.exit(99)

# ============================================================
# 常量定义
# ============================================================

# 协议常量
SERIAL_CMD_PATTERN  = 0xA1B2C3D4
SERIAL_CMD_DTYPE_REQ = 0xEE      # 请求帧 dtype
SERIAL_CMD_DTYPE_RSP = 0xEF      # 响应帧 dtype
SERIAL_HDR_SIZE      = 12
SERIAL_DEFAULT_BAUD  = 115200

# 命令类型 (flag 字段)
BLDR_SYNC     = 0
BLDR_DOWNLOAD = 1
BLDR_ERASE    = 3
BLDR_BOOT     = 4
BLDR_READ     = 5
BLDR_WRITE    = 6

# 下载标志
BLDR_COMMAND_MASK     = 0x3F
BLDR_COMMAND_EXT_MASK = 0xC0
BLDR_DOWNLOAD_FIRST   = 0x40
BLDR_DOWNLOAD_LAST    = 0x80
BLDR_READ_BATCH       = 0x40

# 响应状态
BLDR_COMMAND_SUCCESS      = 0
BLDR_COMMAND_BAD_CHECKSUM = 4

# App Target
FLASH_APP = 1
RAM_APP   = 0
OTP_APP   = 2

# 地址
BLDR_FLASH_BASE      = 0x10000000
BLDR_UART_BAUD_BASE  = 0x41001111
BLDR_BLE_MAC_BASE    = 0x10001C00

# 下载参数
MAX_DOWNLOAD_SIZE    = 1024
MAX_SYNC_INTERVAL_MS = 30
SERIAL_READ_TIMEOUT_S = 0.005
SYNC_RECV_BUFFER_MAX = 4096

# 波特率映射 (值 -> 分频器)
# XTAL(0x01000000) + divider
BAUD_TABLE = {
    115200:  0x0D,
    128000:  0x0C000B,
    230400:  0x080006,
    256000:  0x0D0005,
    512000:  0x0F0002,
    1000000: 0x080001,
}

DEFAULT_ERASE_BLOCKS = 64   # Legacy TS8001 default; write CLI resolves blocks from the selected chip.

FLASH_SECTOR_SIZE = 0x1000
CHIP_FLASH_SIZE_DEFAULTS = {
    "TS8001": int(os.getenv("TS800X_FLASH_SIZE", "0x40000"), 0),
    "TS8100": int(os.getenv("TS8100_FLASH_SIZE", os.getenv("TS810X_FLASH_SIZE", "0x80000")), 0),
}


def get_chip_flash_size(chip: str) -> int:
    """Return the configured Flash capacity for an explicitly selected chip."""
    normalized = str(chip).strip().upper()
    if normalized not in CHIP_FLASH_SIZE_DEFAULTS:
        raise ValueError(f"unsupported chip '{chip}'; choose TS8001 or TS8100")
    size = CHIP_FLASH_SIZE_DEFAULTS[normalized]
    if size <= 0 or size % FLASH_SECTOR_SIZE:
        raise ValueError(f"invalid Flash size for {normalized}: 0x{size:X}")
    return size


def get_chip_erase_blocks(flash_size: int) -> int:
    """Return the complete-chip erase block count for the 4 KiB ROM erase unit."""
    if flash_size <= 0 or flash_size % FLASH_SECTOR_SIZE:
        raise ValueError("Flash size must be a positive multiple of 4096 bytes")
    return flash_size // FLASH_SECTOR_SIZE


# ============================================================
# 协议工具函数
# ============================================================

def parse_hex(hex_path: str, max_span: int = 0x40000) -> tuple[bytes, int]:
    """解析 Intel HEX (.hex) 文件，提取连续二进制数据。

    支持 32 位线性地址拓展 (Record Type 0x04)，
    自动合并地址连续的段，返回从最低地址开始的连续 .bin 数据。
    """
    segments = []  # [(addr, data), ...]
    base_addr = 0
    line_no = 0

    saw_eof = False
    with open(hex_path, 'r', encoding='ascii') as f:
        for line in f:
            line_no += 1
            line = line.strip()
            if not line:
                continue
            if line[0] != ':':
                raise ValueError(f"{hex_path}:{line_no}: Intel HEX 记录缺少 ':'")

            try:
                record = bytes.fromhex(line[1:])
            except ValueError as exc:
                raise ValueError(f"{hex_path}:{line_no}: 非法十六进制记录") from exc
            if len(record) < 5 or len(record) != record[0] + 5:
                raise ValueError(f"{hex_path}:{line_no}: 记录长度错误")
            if sum(record) & 0xFF:
                raise ValueError(f"{hex_path}:{line_no}: checksum 错误")

            byte_count = record[0]
            address = struct.unpack('>H', record[1:3])[0]
            record_type = record[3]
            data = record[4:4 + byte_count]

            if record_type == 0x04:  # Extended Linear Address
                if byte_count != 2:
                    raise ValueError(f"{hex_path}:{line_no}: 线性地址记录长度错误")
                base_addr = struct.unpack('>H', data)[0] << 16
            elif record_type == 0x02:  # Extended Segment Address
                if byte_count != 2:
                    raise ValueError(f"{hex_path}:{line_no}: 段地址记录长度错误")
                base_addr = struct.unpack('>H', data)[0] << 4
            elif record_type == 0x00:  # Data Record
                addr = base_addr + address
                segments.append((addr, data))
            elif record_type == 0x01:  # EOF
                saw_eof = True
                break
            elif record_type not in (0x03, 0x05):
                raise ValueError(f"{hex_path}:{line_no}: 不支持的记录类型 0x{record_type:02X}")

    if not segments:
        raise ValueError(f"{hex_path}: 无有效数据记录")
    if not saw_eof:
        raise ValueError(f"{hex_path}: 缺少 EOF 记录")

    # 排序，找起止地址
    segments.sort(key=lambda x: x[0])
    start_addr = segments[0][0]
    end_addr = max(seg[0] + len(seg[1]) for seg in segments)
    if end_addr - start_addr > max_span:
        raise ValueError(
            f"{hex_path}: HEX 地址跨度 {end_addr - start_addr} 超过限制 {max_span}"
        )

    # 合并成连续块
    result = bytearray(b'\xFF' * (end_addr - start_addr))
    occupied = bytearray(end_addr - start_addr)
    for addr, data in segments:
        offset = addr - start_addr
        if any(occupied[offset:offset + len(data)]):
            raise ValueError(f"{hex_path}: 数据记录地址重叠 0x{addr:08X}")
        result[offset:offset + len(data)] = data
        occupied[offset:offset + len(data)] = b'\x01' * len(data)

    return bytes(result), start_addr


def is_hex_file(path: str) -> bool:
    """判断文件是否为 .hex 格式（扩展名校验 + 内容首字符校验）"""
    if not path.lower().endswith('.hex'):
        return False
    try:
        with open(path, 'r') as f:
            first_char = f.read(1)
            return first_char == ':'
    except Exception:
        return False


def checksum32(data: bytes) -> int:
    """uint32 累加校验和 (低 32 位)"""
    return sum(data) & 0xFFFFFFFF


def checksum16(data: bytes) -> int:
    """uint16 累加校验和 (低 16 位)"""
    return sum(data) & 0xFFFF


def get_command_var(cmd_type: int, target: int = FLASH_APP) -> int:
    """计算命令帧 var 字段，与参考下载工具保持一致。"""
    var = 0
    base = cmd_type & BLDR_COMMAND_MASK
    if base == BLDR_DOWNLOAD:
        var |= target << 8
        if (cmd_type & BLDR_COMMAND_EXT_MASK) & BLDR_DOWNLOAD_FIRST:
            var |= 1 << 10
    elif base == BLDR_READ:
        if (cmd_type & BLDR_COMMAND_EXT_MASK) & BLDR_READ_BATCH:
            var = (1 << 4)
    return var


def build_command(flag: int, payload: bytes = b'', var: int = 0) -> bytes:
    """构建标准命令帧：12B header + 4B csum + payload"""
    pkt_len = 4 + len(payload) if payload else 0

    # 构建 header 前 10 字节（不含 var1）
    header = struct.pack('<IBBH', SERIAL_CMD_PATTERN, SERIAL_CMD_DTYPE_REQ, flag, var)
    header += struct.pack('<H', pkt_len)
    # header 目前 10 字节

    # var1 = 前 10 字节累加校验和的低 16 位
    var1 = checksum16(header)
    header += struct.pack('<H', var1)
    # header 共 12 字节

    # payload 校验和 (4B) + payload
    if payload:
        psum = checksum32(payload)
        return header + struct.pack('<I', psum) + payload
    return header


def build_download_packets(bin_data: bytes, flash_addr: int = BLDR_FLASH_BASE
                           ) -> list:
    """将固件拆分为下载命令包列表。

    首包: type = BLDR_DOWNLOAD | BLDR_DOWNLOAD_FIRST, payload = addr(4B) + data
    后续包: type = BLDR_DOWNLOAD, payload = data
    每包固件数据最大 1024 字节；首包地址不计入该上限。
    """
    if not bin_data:
        raise ValueError("固件数据不能为空")
    if flash_addr < BLDR_FLASH_BASE or flash_addr % 4:
        raise ValueError("Flash 地址必须位于应用区且按 4 字节对齐")

    packets = []
    remaining = len(bin_data)
    offset = 0
    is_first = True

    while remaining > 0:
        chunk_size = min(remaining, MAX_DOWNLOAD_SIZE)
        cmd_type = BLDR_DOWNLOAD

        if is_first:
            cmd_type |= BLDR_DOWNLOAD_FIRST
            var = get_command_var(cmd_type, FLASH_APP)
            payload = struct.pack('<I', flash_addr) + bin_data[offset:offset + chunk_size]
            is_first = False
        else:
            var = get_command_var(cmd_type, FLASH_APP)
            payload = bin_data[offset:offset + chunk_size]

        flag = cmd_type & BLDR_COMMAND_MASK
        cmd = build_command(flag, payload, var)
        packets.append(cmd)

        remaining -= chunk_size
        offset += chunk_size

    return packets


def parse_response(data: bytes) -> tuple:
    """解析标准响应帧。返回 (flag, payload) 或 (None, None)"""
    if len(data) < SERIAL_HDR_SIZE:
        return None, None

    # 扫描 pattern
    for i in range(len(data) - SERIAL_HDR_SIZE + 1):
        pattern = struct.unpack_from('<I', data, i)[0]
        if pattern != SERIAL_CMD_PATTERN:
            continue

        if i + SERIAL_HDR_SIZE > len(data):
            return None, None

        dtype = data[i + 4]
        if dtype != SERIAL_CMD_DTYPE_RSP:
            continue

        flag = data[i + 5]
        pkt_len = struct.unpack_from('<H', data, i + 8)[0]
        total_len = SERIAL_HDR_SIZE + pkt_len

        if len(data) - i < total_len:
            continue

        header = data[i:i + SERIAL_HDR_SIZE]
        expected_header_sum = struct.unpack_from('<H', header, 10)[0]
        if checksum16(header[:10]) != expected_header_sum:
            continue

        # SYNC 等无 payload 响应只有 12 字节 header，len 字段为 0。
        if pkt_len == 0:
            return flag, b''
        if pkt_len < 4:
            continue

        expected_payload_sum = struct.unpack_from('<I', data, i + SERIAL_HDR_SIZE)[0]
        payload_start = i + SERIAL_HDR_SIZE + 4
        payload = data[payload_start:i + total_len]
        if checksum32(payload) != expected_payload_sum:
            continue
        return flag, bytes(payload)

    return None, None


class UARTBootloader:
    """TS800X UART Bootloader 协议实现"""

    def __init__(self, port: str, baud: int = SERIAL_DEFAULT_BAUD,
                 timeout_ms: int = 5000, verbose: bool = False):
        self.port_name = port
        self.target_baud = baud
        self.timeout_ms = timeout_ms
        self.verbose = verbose
        self.serial: serial.Serial | None = None
        self._recv_buf = bytearray()

    # ---- 连接管理 ----

    def connect(self, retries: int = 0) -> bool:
        """打开串口"""
        for attempt in range(retries + 1):
            try:
                self.serial = serial.Serial(
                    port=self.port_name,
                    baudrate=SERIAL_DEFAULT_BAUD,
                    bytesize=serial.EIGHTBITS,
                    parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_ONE,
                    timeout=SERIAL_READ_TIMEOUT_S,
                    write_timeout=0.5,
                )
                self._log(f"串口 {self.port_name} 已打开 (115200 8N1)")
                return True
            except serial.SerialException as exc:
                self._log(f"ERROR: 打开串口失败 ({attempt + 1}/{retries + 1}): {exc}")
                if attempt < retries:
                    time.sleep(0.2)
        return False

    def disconnect(self):
        """关闭串口"""
        if self.serial and self.serial.is_open:
            self.serial.close()
            self._log(f"串口 {self.port_name} 已关闭")

    def _set_baud(self, baud: int):
        """本地切换波特率"""
        if self.serial and self.serial.is_open:
            self.serial.baudrate = baud
            self._log(f"本地波特率切换为 {baud}")

    # ---- 基础收发 ----

    def _log(self, msg: str):
        """输出日志"""
        ts = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(f"[{ts}] [{self.port_name}] {msg}")

    def _vlog(self, msg: str):
        """详细日志（仅 verbose 模式）"""
        if self.verbose:
            self._log(msg)

    def flush_input(self):
        """清空输入缓冲区"""
        if self.serial and self.serial.is_open:
            self.serial.reset_input_buffer()

    def send_command(self, cmd: bytes, timeout_ms: int | None = None
                     ) -> bytes | None:
        """发送命令并等待响应。

        返回完整响应帧，超时返回 None。
        """
        if timeout_ms is None:
            timeout_ms = self.timeout_ms
        if not self.serial or not self.serial.is_open:
            self._log("ERROR: 串口未打开")
            return None

        self.flush_input()
        self.serial.write(cmd)
        self.serial.flush()

        # 计算传输时间（参考 C++ timeout 计算逻辑）
        transfer_time = 0
        flag = cmd[5] if len(cmd) > 5 else 0
        if flag == BLDR_READ and len(cmd) > 6 and cmd[6] == 0x10:
            # Read blocks: +200ms
            transfer_time = 200
        elif flag == BLDR_DOWNLOAD:
            transfer_time = 1000
        elif flag == BLDR_ERASE:
            transfer_time = 1000

        baud = self.serial.baudrate if self.serial.baudrate else SERIAL_DEFAULT_BAUD
        if baud <= 9600:
            transfer_time += len(cmd)
        else:
            transfer_time += int(len(cmd) / (baud / 8 / 1000))

        total_timeout = (timeout_ms + transfer_time) / 1000.0
        deadline = time.monotonic() + total_timeout

        recv_buf = bytearray()
        while time.monotonic() < deadline:
            try:
                chunk = self.serial.read(256)
                if chunk:
                    recv_buf.extend(chunk)
                    flag, payload = parse_response(bytes(recv_buf))
                    if flag is not None:
                        return bytes(recv_buf)
                    # 检查是否有 LOAD BOOT 等特殊响应
                    if b'LOAD' in recv_buf or b'BOOT' in recv_buf:
                        return bytes(recv_buf)
            except serial.SerialException:
                break
            time.sleep(0.005)

        return None

    def step_sync(self) -> bool:
        """Step 1: SYNC — 与 bootloader 建立连接"""
        self._log("SYNC: 发送同步命令...")
        self.flush_input()

        sync_cmd = build_command(BLDR_SYNC)
        deadline = time.monotonic() + self.timeout_ms / 1000.0

        recv_buf = bytearray()
        while time.monotonic() < deadline:
            try:
                self.serial.write(sync_cmd)
                self.serial.flush()
            except serial.SerialException as exc:
                self._log(f"SYNC: 串口写入失败: {exc}")
                return False

            # 短轮询（30ms 内等响应）
            poll_deadline = time.monotonic() + MAX_SYNC_INTERVAL_MS / 1000.0
            while time.monotonic() < poll_deadline:
                try:
                    chunk = self.serial.read(64)
                    if chunk:
                        self._vlog(f"SYNC RX: {chunk.hex().upper()}")
                        recv_buf.extend(chunk)
                        flag, _ = parse_response(bytes(recv_buf))
                        if flag is not None:
                            if flag == BLDR_COMMAND_SUCCESS:
                                self._log("SYNC: OK")
                                return True
                            else:
                                self._log(f"SYNC: 收到错误响应 flag={flag:#04x}")
                                recv_buf.clear()
                except serial.SerialException as exc:
                    self._log(f"SYNC: 串口读取失败: {exc}")
                    return False
                time.sleep(0.002)

            if len(recv_buf) > SYNC_RECV_BUFFER_MAX:
                del recv_buf[:-(SERIAL_HDR_SIZE + 4)]

        self._log("SYNC: 超时")
        return False

    def step_wait_sync(self, total_timeout_ms: int = 30000) -> bool:
        """连续 SYNC 重试循环（--wait-reset 模式专用）。

        以 30ms 间隔反复发送 SYNC，等待用户按 RESET 使芯片进入 bootloader。
        每 5 秒输出一次进度。返回 True 表示 SYNC 成功。
        """
        if not self.serial or not self.serial.is_open:
            self._log("ERROR: 串口未打开，无法执行 SYNC")
            return False

        self._log("SYNC: 等待芯片进入 bootloader (请按 RESET 按键)...")
        self.flush_input()

        sync_cmd = build_command(BLDR_SYNC)
        deadline = time.monotonic() + total_timeout_ms / 1000.0
        last_progress = 0

        recv_buf = bytearray()
        while time.monotonic() < deadline:
            try:
                self.serial.write(sync_cmd)
                self.serial.flush()
            except serial.SerialException as exc:
                self._log(f"SYNC: 串口写入失败: {exc}")
                return False

            # 短轮询等待响应 (30ms)
            poll_deadline = time.monotonic() + MAX_SYNC_INTERVAL_MS / 1000.0
            while time.monotonic() < poll_deadline:
                try:
                    chunk = self.serial.read(64)
                    if chunk:
                        self._vlog(f"SYNC RX: {chunk.hex().upper()}")
                        recv_buf.extend(chunk)
                        flag, _ = parse_response(bytes(recv_buf))
                        if flag is not None:
                            if flag == BLDR_COMMAND_SUCCESS:
                                self._log("SYNC: OK - 检测到 bootloader")
                                return True
                            else:
                                self._log(f"SYNC: 收到错误响应 flag={flag:#04x}")
                                recv_buf.clear()
                except serial.SerialException as exc:
                    self._log(f"SYNC: 串口读取失败: {exc}")
                    return False
                time.sleep(0.002)

            if len(recv_buf) > SYNC_RECV_BUFFER_MAX:
                del recv_buf[:-(SERIAL_HDR_SIZE + 4)]

            # 进度报告(每 5 秒)
            elapsed_s = total_timeout_ms / 1000.0 - (deadline - time.monotonic())
            progress = int(elapsed_s) // 5
            if progress > last_progress:
                last_progress = progress
                remaining = int(deadline - time.monotonic())
                self._log(f"SYNC: 等待中... (剩余 {remaining}s) 请按 RESET 按键")

        self._log("SYNC: 超时 - 未检测到 bootloader, 请检查接线和 RESET 按键")
        return False

    def step_change_baud(self, new_baud: int) -> bool:
        """Step 2: 切换波特率"""
        if new_baud not in BAUD_TABLE:
            self._log(f"BAUD: 不支持的波特率 {new_baud}")
            return False

        self._log(f"BAUD: 切换波特率 {SERIAL_DEFAULT_BAUD} -> {new_baud}")

        divs = 0x01000000 + BAUD_TABLE[new_baud]  # XTAL clock source
        payload = struct.pack('<II', BLDR_UART_BAUD_BASE, divs)
        payload += b'\x00\x00'  # 补齐 10 字节

        cmd = build_command(BLDR_WRITE, payload, var=0)
        rsp = self.send_command(cmd)

        if rsp is None:
            self._log("BAUD: 无响应")
            return False

        flag, _ = parse_response(rsp)
        if flag == BLDR_COMMAND_SUCCESS:
            self._set_baud(new_baud)
            self._log(f"BAUD: 切换成功 ({new_baud})")
            return True

        self._log(f"BAUD: 失败 flag={flag}")
        return False

    def step_erase(self, blocks: int = DEFAULT_ERASE_BLOCKS) -> bool:
        """Step 3: 擦除 Flash"""
        self._log(f"ERASE: 擦除 {blocks} 块 ({blocks * 4}KB)...")

        payload = struct.pack('<II', BLDR_FLASH_BASE, blocks)
        cmd = build_command(BLDR_ERASE, payload, var=0)
        rsp = self.send_command(cmd)

        if rsp is None:
            self._log("ERASE: 无响应")
            return False

        flag, _ = parse_response(rsp)
        if flag == BLDR_COMMAND_SUCCESS:
            self._log("ERASE: 完成")
            return True

        self._log(f"ERASE: 失败 flag={flag}")
        return False

    def step_download(self, packets: list) -> tuple:
        """Step 4: 下载固件。返回 (success, failed_index)"""
        total = len(packets)
        self._log(f"DOWNLOAD: 开始 ({total} 包, {total * MAX_DOWNLOAD_SIZE // 1024}KB)")

        for idx, packet in enumerate(packets):
            rsp = self.send_command(packet)
            if rsp is None:
                self._log(f"DOWNLOAD: 包 {idx + 1}/{total} 无响应")
                return False, idx

            flag, _ = parse_response(rsp)
            if flag != BLDR_COMMAND_SUCCESS:
                self._log(f"DOWNLOAD: 包 {idx + 1}/{total} 失败 flag={flag}")
                return False, idx

            # 每 10 包或最后一包输出进度
            if self.verbose or (idx + 1) % 10 == 0 or (idx + 1) == total:
                pct = (idx + 1) * 100 // total
                self._log(f"DOWNLOAD: {idx + 1}/{total} ({pct}%)")

        self._log("DOWNLOAD: 完成")
        return True, -1

    def step_boot(self, flash_addr: int, allow_no_response: bool = False) -> bool:
        """Step 5: BOOT — 启动固件"""
        self._log(f"BOOT: 跳转到 0x{flash_addr:08X}...")

        payload = struct.pack('<I', flash_addr)
        cmd = build_command(BLDR_BOOT, payload, var=0)
        rsp = self.send_command(cmd)

        if rsp is None:
            if allow_no_response:
                self._log("BOOT: 无响应，按显式兼容选项接受（结果未确认）")
                return True
            self._log("BOOT: 无响应，无法确认跳转结果")
            return False

        flag, _ = parse_response(rsp)
        if flag == BLDR_COMMAND_SUCCESS:
            self._log("BOOT: OK")
            return True

        self._log(f"BOOT: 失败 flag={flag}")
        return False

    # ---- 编排方法 ----

    def download(self, bin_data: bytes, *,
                 flash_addr: int = BLDR_FLASH_BASE,
                 target_baud: int | None = None,
                 do_erase: bool = False,
                 erase_blocks: int = DEFAULT_ERASE_BLOCKS,
                 allow_boot_no_response: bool = False,
                 ) -> bool:
        """正常下载流程：SYNC → [BAUD] → [ERASE] → DOWNLOAD → BOOT"""
        # 1. SYNC
        if not self.step_sync():
            return False

        # 2. BAUD (可选)
        if target_baud and target_baud != SERIAL_DEFAULT_BAUD:
            if not self.step_change_baud(target_baud):
                return False

        # 3. ERASE (可选)
        if do_erase:
            if not self.step_erase(erase_blocks):
                return False

        # 4. DOWNLOAD
        packets = build_download_packets(bin_data, flash_addr)
        ok, _ = self.step_download(packets)
        if not ok:
            return False

        # 5. BOOT
        return self.step_boot(flash_addr, allow_boot_no_response)


def show_reset_popup(port_name: str, timeout_s: int = 30, sync_ok: list = None) -> None:
    """非阻塞弹窗提示用户按 RESET 按键。

    后台持续 SYNC，检测到 bootloader 后自动关闭弹窗。
    不可用时降级为控制台提示。
    """
    message = (
        f"请在 [{port_name}] 开发板上按一下 RESET 按键\n"
        f"检测到 bootloader 后弹窗将自动消失\n\n"
        f"同步超时: {timeout_s} 秒"
    )
    try:
        import tkinter as tk

        root = tk.Tk()
        root.title("等待复位 - TS800X UART Download")
        root.attributes('-topmost', True)
        root.geometry("380x160+500+300")

        label = tk.Label(root, text=message, font=("", 11), justify="left")
        label.pack(pady=10, padx=20)

        status = tk.Label(root, text="等待 RESET...", font=("", 10), fg="gray")
        status.pack()

        def check_sync():
            if sync_ok and sync_ok[0]:
                root.destroy()
                return
            elapsed = (time.monotonic() - start_time)
            if elapsed > timeout_s:
                status.config(text="超时，请重试", fg="red")
                root.after(1000, root.destroy)
                return
            status.config(text=f"等待 RESET... ({int(timeout_s - elapsed)}s)")
            root.after(200, check_sync)

        start_time = time.monotonic()
        root.after(200, check_sync)
        root.mainloop()
    except Exception:
        # 降级: 控制台提示
        print(f"\n{'=' * 60}")
        print(f"  ⚠️  请在 [{port_name}] 开发板上按一下 RESET 按键  ⚠️")
        print(f"      检测到 bootloader 后将自动继续...")
        print(f"      同步超时: {timeout_s} 秒")
        print(f"{'=' * 60}")
        # 控制台降级: 轮询等待 SYNC
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if sync_ok and sync_ok[0]:
                print(f"  ✓ 检测到 bootloader!")
                break
            time.sleep(0.3)
        else:
            print(f"  [TIMEOUT] 超时")


def _do_wait_reset_download(bl: UARTBootloader, bin_data: bytes,
                            flash_addr: int, port_name: str, args) -> bool:
    """手动复位下载: 先连串口 → 后台连续 SYNC → 弹窗 → 下载。

    关键设计: 串口在弹窗之前就已打开，SYNC 在后台线程中持续发送。
    用户看到弹窗后按 RESET，芯片立即进入 bootloader，正在运行的 SYNC 即刻捕获。
    解决了"弹窗→开串口→SYNC"之间 bootloader 窗口丢失的问题。

    自行管理 connect/disconnect 生命周期。
    """
    import threading

    # 使用 --timeout 参数，但至少给 10 秒让用户有时间按 RESET
    WAIT_SYNC_MS = max(args.timeout, 10000) if args.timeout else 30000

    if not bl.connect(args.retries):
        return False

    try:
        # 后台线程: 弹窗之前就开始连续发送 SYNC
        sync_ok = [False]

        def _sync_worker():
            sync_ok[0] = bl.step_wait_sync(total_timeout_ms=WAIT_SYNC_MS)

        if args.no_popup:
            print(f"  请在 [{port_name}] 开发板上按一下 RESET，等待 ROM SYNC...")

        t = threading.Thread(target=_sync_worker, daemon=True)
        t.start()

        # 确保 SYNC 线程已经开始发送（不等的话弹窗可能先于首次 SYNC 出现）
        time.sleep(0.15)

        if not args.no_popup:
            # 弹窗期间后台 SYNC 持续发送，检测成功后自动关闭。
            # 弹窗超时与 SYNC 超时保持一致，避免用户按了 RESET 但弹窗不消失
            popup_timeout_s = WAIT_SYNC_MS // 1000
            show_reset_popup(port_name, timeout_s=popup_timeout_s, sync_ok=sync_ok)

        # 等待 SYNC 线程结束（成功则立即返回，否则等自然超时）
        t.join(timeout=35)

        if not sync_ok[0]:
            print(f"  [TIMEOUT]  超时未检测到 RESET, 可重试")
            return False

        if args.sync_only:
            bl._log("SYNC-ONLY: 已确认 ROM bootloader 响应，未执行擦除或下载")
            return True

        # SYNC 成功 → 继续下载流程
        ok = True
        if args.baud != SERIAL_DEFAULT_BAUD:
            if not bl.step_change_baud(args.baud):
                ok = False
        # --wait-reset: 遵循 --erase 参数语义
        if ok and args.erase:
            if not bl.step_erase(args.erase_blocks):
                ok = False
        if ok:
            packets = build_download_packets(bin_data, flash_addr)
            ok, _ = bl.step_download(packets)
        if ok:
            ok = bl.step_boot(flash_addr, args.allow_boot_no_response)

        return ok
    finally:
        bl.disconnect()


def scan_ports() -> list:
    """扫描可用串口"""
    ports = []
    for port in serial.tools.list_ports.comports():
        ports.append({
            'device': port.device,
            'description': port.description,
            'hwid': port.hwid,
        })
    return ports


def sort_ports(port_names: list) -> list:
    """按 COM 号从小到大排序"""
    def com_key(name: str) -> int:
        name_upper = name.strip().upper()
        if name_upper.startswith('COM'):
            try:
                return int(name_upper[3:])
            except ValueError:
                pass
        return 0x7FFFFFFF

    return sorted(port_names, key=com_key)


def select_port(port_arg: str | None) -> str:
    """选择目标串口：指定或自动选第一个可用"""
    available = scan_ports()
    if not available:
        print("错误: 未检测到可用串口")
        sys.exit(2)

    if port_arg:
        # 验证指定串口是否存在
        avail_names = [p['device'] for p in available]
        if port_arg not in avail_names:
            print(f"错误: 串口 {port_arg} 不存在")
            print(f"可用串口: {', '.join(avail_names)}")
            sys.exit(2)
        return port_arg

    # 自动选第一个
    return available[0]['device']


# ============================================================
# 主入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description='TS800X UART Bootloader 固件下载工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  python uart_download.py --list
  python uart_download.py --firmware firmware.hex --chip TS8001 --port COM3 --erase
  python uart_download.py --port COM3 --wait-reset --sync-only -V
  python uart_download.py --port COM3 --wait-reset --sync-only --no-popup -V
        ''',
    )

    # 主要参数
    parser.add_argument('--firmware', '-f', metavar='PATH', dest='bin',
                        help='固件文件路径（支持 .bin / .hex）')
    parser.add_argument('--bin', metavar='PATH', dest='bin',
                        help='[已弃用] 请使用 --firmware，为兼容保留此别名')
    parser.add_argument('--port', metavar='PORT',
                        help='目标串口 (如 COM3)，不指定时自动选第一个可用')
    parser.add_argument('--ports', metavar='PORTS',
                        help='批量烧录: 逗号分隔的串口号 (如 COM3,COM4,COM5)')

    # 下载选项
    parser.add_argument('--baud', type=int, default=SERIAL_DEFAULT_BAUD,
                        choices=list(BAUD_TABLE.keys()),
                        help=f'下载波特率 (默认: {SERIAL_DEFAULT_BAUD})')
    parser.add_argument('--wait-reset', action='store_true',
                        help='等待用户按 RESET 键进入 bootloader (30 秒超时)')
    parser.add_argument('--sync-only', action='store_true',
                        help='仅配合 --wait-reset 探测 ROM bootloader，不擦除或下载')
    parser.add_argument('--no-popup', action='store_true',
                        help='等待 RESET 时只输出控制台提示，不显示 tkinter 弹窗')
    parser.add_argument('--erase', action='store_true',
                        help='下载前整片擦除；实际固件写入必需')
    parser.add_argument('--chip', choices=('TS8001', 'TS8100'), default=None,
                        help='目标芯片型号；实际写入时必填，SYNC-only 可省略')
    parser.add_argument('--erase-blocks', type=int,
                        default=None, metavar='N',
                        help='擦除块数；使用 --erase 时必须覆盖整片 Flash（每块 4KB）')
    parser.add_argument('--address', type=lambda value: int(value, 0),
                        default=BLDR_FLASH_BASE, metavar='ADDR',
                        help='BIN 烧录地址（默认: 0x10000000；HEX 使用文件内地址）')
    parser.add_argument('--flash-size', type=lambda value: int(value, 0),
                        default=None, metavar='BYTES',
                        help='Flash 容量；默认按 --chip 选择 TS8001/TS8100 配置，可显式覆盖')
    parser.add_argument('--allow-boot-no-response', action='store_true',
                        help='兼容旧 Bootloader：BOOT 无响应时仍继续，但结果未确认')

    # 行为选项
    parser.add_argument('--timeout', type=int, default=5000,
                        metavar='MS',
                        help='每步命令超时 ms (默认: 5000)')
    parser.add_argument('--retries', type=int, default=1,
                        metavar='N',
                        help='打开串口的额外重试次数（默认: 1；不会重复发送固件包）')
    parser.add_argument('--verbose', '-V', action='store_true',
                        help='详细日志输出')
    parser.add_argument('--list', '-l', action='store_true',
                        help='列出可用串口并退出')

    args = parser.parse_args()

    # --list 模式
    if args.list:
        ports = scan_ports()
        if not ports:
            print("未检测到可用串口")
            return 2
        else:
            print(f"检测到 {len(ports)} 个串口:")
            print(f"{'设备':<10} {'描述':<30} {'硬件ID'}")
            print("-" * 70)
            for p in ports:
                print(f"{p['device']:<10} {p['description']:<30} {p['hwid']}")
        return 0

    # 验证参数
    if args.port and args.ports:
        parser.error("--port 和 --ports 不能同时使用")

    if args.sync_only and not args.wait_reset:
        parser.error("--sync-only 必须与 --wait-reset 一起使用")
    if args.no_popup and not args.wait_reset:
        parser.error("--no-popup 必须与 --wait-reset 一起使用")
    if args.sync_only and args.erase:
        parser.error("--sync-only 不允许使用 --erase")
    if not args.sync_only and not args.bin:
        parser.error("需要 --firmware 参数指定固件文件，或使用 --sync-only/--list")

    if args.sync_only:
        args.flash_size = args.flash_size or 0
        args.erase_blocks = args.erase_blocks or 0
    else:
        if not args.chip:
            parser.error("固件写入必须显式指定 --chip TS8001 或 --chip TS8100")
        if not args.erase:
            parser.error("UART 固件写入必须使用 --erase 执行整片擦除")
        try:
            args.flash_size = args.flash_size or get_chip_flash_size(args.chip)
            full_chip_blocks = get_chip_erase_blocks(args.flash_size)
        except ValueError as exc:
            parser.error(str(exc))
        args.erase_blocks = args.erase_blocks if args.erase_blocks is not None else full_chip_blocks
        if args.erase_blocks <= 0 or args.erase_blocks * FLASH_SECTOR_SIZE > args.flash_size:
            parser.error("--erase-blocks 必须在 Flash 容量范围内")
        if args.erase and args.erase_blocks != full_chip_blocks:
            parser.error("--erase 必须覆盖整片 Flash；--erase-blocks 必须等于完整芯片块数")

    if args.retries < 0 or args.retries > 10:
        parser.error("--retries 范围: 0-10")

    bin_data = b''
    flash_addr = args.address
    if not args.sync_only:
        # 验证固件文件 — 支持 .bin 和 .hex 两种格式
        try:
            if is_hex_file(args.bin):
                print(f"检测到 Intel HEX 格式，自动解析: {args.bin}")
                bin_data, flash_addr = parse_hex(args.bin, args.flash_size)
                if flash_addr < BLDR_FLASH_BASE and flash_addr + len(bin_data) <= args.flash_size:
                    flash_addr += BLDR_FLASH_BASE
                print(f"解析完成: 地址 0x{flash_addr:08X} - 0x{flash_addr + len(bin_data):08X}")
            else:
                with open(args.bin, 'rb') as f:
                    bin_data = f.read()
                flash_addr = args.address
        except FileNotFoundError:
            print(f"错误: 固件文件不存在: {args.bin}")
            return 3
        except Exception as e:
            print(f"错误: 读取固件文件失败: {e}")
            return 3

        if not bin_data:
            print(f"错误: 固件文件为空: {args.bin}")
            return 3

        flash_end = flash_addr + len(bin_data)
        allowed_end = BLDR_FLASH_BASE + args.flash_size
        if flash_addr < BLDR_FLASH_BASE or flash_addr % 4 != 0 or flash_end > allowed_end:
            print(
                f"错误: 固件地址范围 0x{flash_addr:08X}-0x{flash_end:08X} "
                f"超出/不对齐，允许范围 0x{BLDR_FLASH_BASE:08X}-0x{allowed_end:08X}"
            )
            return 3

        print(f"固件大小: {len(bin_data)} bytes ({len(bin_data) / 1024:.1f} KB)")

    # 确定目标串口列表
    if args.ports:
        target_ports = sort_ports([p.strip() for p in args.ports.split(',')])
    else:
        target_ports = [select_port(args.port)]

    print(f"目标串口: {', '.join(target_ports)}")

    # 执行下载
    results = {}
    for port in target_ports:
        print(f"\n{'=' * 60}")
        operation_name = "SYNC 探测" if args.sync_only else "烧录"
        print(f"开始{operation_name} {port}")
        print(f"{'=' * 60}")

        # --wait-reset: 独立路径（先连串口 → 后台 SYNC → 弹窗 → 下载）
        if args.wait_reset:
            bl = UARTBootloader(port, baud=args.baud,
                               timeout_ms=args.timeout,
                               verbose=args.verbose)
            ok = _do_wait_reset_download(bl, bin_data, flash_addr, port, args)
            results[port] = ok
            result_text = "SYNC 探测成功" if args.sync_only else "烧录成功"
            if not ok:
                result_text = "SYNC 探测失败" if args.sync_only else "烧录失败"
            print(f"[{port}] ====== {result_text} ======")
            continue

        # Target must already be in ROM bootloader; use --wait-reset otherwise.
        bl = UARTBootloader(port, baud=args.baud,
                           timeout_ms=args.timeout,
                           verbose=args.verbose)

        if not bl.connect(args.retries):
            results[port] = False
            continue

        try:
            ok = bl.download(
                bin_data,
                flash_addr=flash_addr,
                target_baud=args.baud,
                do_erase=args.erase,
                erase_blocks=args.erase_blocks,
                allow_boot_no_response=args.allow_boot_no_response,
            )
        finally:
            bl.disconnect()

        results[port] = ok
        if ok:
            print(f"[{port}] ====== 烧录成功 ======")
        else:
            print(f"[{port}] ====== 烧录失败 ======")

    # 汇总
    print(f"\n{'=' * 60}")
    ok_count = sum(1 for v in results.values() if v)
    ng_count = len(results) - ok_count
    summary_name = "SYNC 探测结果" if args.sync_only else "烧录结果"
    print(f"{summary_name}: {ok_count} 成功, {ng_count} 失败")
    for port, ok in results.items():
        status = "OK" if ok else "NG"
        print(f"  [{status}] {port}")
    print(f"{'=' * 60}")

    if ng_count == 0:
        return 0
    elif ok_count == 0:
        return 4
    else:
        return 1  # 部分失败


if __name__ == '__main__':
    sys.exit(main())
