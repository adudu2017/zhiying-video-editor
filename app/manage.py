import argparse
import getpass
from .core import password_hash


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command', choices=['password-hash'])
    parser.parse_args()
    value=getpass.getpass('管理员密码（至少12位）: ')
    if len(value)<12:
        raise SystemExit('密码需至少12位')
    if value!=getpass.getpass('再次输入: '):
        raise SystemExit('两次密码不一致')
    print(password_hash(value))


if __name__=='__main__':
    main()
